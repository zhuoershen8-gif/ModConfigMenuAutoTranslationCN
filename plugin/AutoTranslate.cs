using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using BepInEx;
using ConfigurationManager;
using HarmonyLib;

namespace BetterBepInExZhConfig;

// 2.0.0: only new/uncovered display strings are sent to a local CPU translator.
// Nothing here changes a config value or sends text over the network.
public sealed partial class ConfigZhPlugin
{
	private const string AutoFileName = "translations.auto.tsv";
	private const string AutoTranslatorName = "ConfigZhTranslator.exe";
	private static int _autoEntries;
	private static bool _autoHooksInstalled;
	private static Process _autoProcess;
	private static bool _autoRunning;
	private static bool _autoRebuildPending;
	private static bool _autoRebuilding;
	private static bool _autoExitDone;
	private static int _autoExitBefore;
	private static string _autoExitStatus;
	private static string _autoAttemptedKey;
	private static int _autoRequestCount;
	private static object _autoModel;
	private static List<SettingEntryBase> _autoBuildSettings;
	private static List<SettingEntryBase> _autoBuildExtra;
	private static List<PluginInfo> _autoBuildWithout;
	private static string _noticeText;
	private static float _noticeUntil;

	private static string AutoPath(string name)
	{
		return string.IsNullOrEmpty(_pluginDir) ? null : Path.Combine(_pluginDir, name);
	}

	private static string TranslatorPath()
	{
		string autoDir = AutoPath("AutoTranslator");
		if (!string.IsNullOrEmpty(autoDir) && File.Exists(Path.Combine(autoDir, AutoTranslatorName)))
			return Path.Combine(autoDir, AutoTranslatorName);
		return AutoPath(AutoTranslatorName);
	}

	private static void LoadAutoTranslations()
	{
		_autoEntries = 0;
		string path = AutoPath(AutoFileName);
		if (string.IsNullOrEmpty(path) || !File.Exists(path)) return;
		try
		{
			int lineNo = 0;
			foreach (string rawLine in File.ReadAllLines(path, Encoding.UTF8))
			{
				lineNo++;
				string line = rawLine.TrimStart('\uFEFF');
				if (line.Length == 0 || line[0] == '#') continue;
				string[] parts = line.Split('\t');
				if (parts.Length != 3)
				{
					_log?.LogWarning(LogPrefix + AutoFileName + " 第 " + lineNo + " 行不是 3 列，已跳过。");
					continue;
				}
				try
				{
					string kind = Encoding.UTF8.GetString(Convert.FromBase64String(parts[0])).Trim().ToLowerInvariant();
					string original = Encoding.UTF8.GetString(Convert.FromBase64String(parts[1]));
					string translation = Encoding.UTF8.GetString(Convert.FromBase64String(parts[2]));
					Dictionary<string, string> dict = DictionaryFor(kind);
					// Bundle < auto < user precedence. On a hot reload, never
					// overwrite an existing/user-supplied entry with the cache.
					if (dict != null && original.Length != 0 && translation.Length != 0 && !dict.ContainsKey(original))
					{
						dict[original] = translation;
						_autoEntries++;
					}
				}
				catch (FormatException)
				{
					_log?.LogWarning(LogPrefix + AutoFileName + " 第 " + lineNo + " 行 Base64 解码失败，已跳过。");
				}
			}
		}
		catch (Exception ex)
		{
			_log?.LogWarning(LogPrefix + "读取离线自动词库失败，本批保留英文：" + ex.Message);
		}
		if (_autoEntries > 0)
		{
			BuildSharedLabels();
			_log?.LogInfo(LogPrefix + "已读取离线自动词库 " + _autoEntries + " 条：" + path);
		}
	}

	private static void CaptureBuildArguments(object instance, IEnumerable<SettingEntryBase> settings, IEnumerable<SettingEntryBase> extra, IEnumerable<PluginInfo> withoutSettings)
	{
		try
		{
			_autoModel = instance;
			_autoBuildSettings = new List<SettingEntryBase>();
			if (settings != null) _autoBuildSettings.AddRange(settings);
			_autoBuildExtra = new List<SettingEntryBase>();
			if (extra != null) _autoBuildExtra.AddRange(extra);
			_autoBuildWithout = new List<PluginInfo>();
			if (withoutSettings != null) _autoBuildWithout.AddRange(withoutSettings);
		}
		catch (Exception ex)
		{
			LogErrorOnce("capture-build", "记录配置刷新参数失败（不影响首次显示汉化）：" + ex.Message);
		}
	}

	private static void InitializeAutoTranslation(Type modelType)
	{
		if (_autoHooksInstalled) return;
		try
		{
			Assembly assembly = modelType.Assembly;
			Type runner = assembly.GetType("BetterBepInEx.BetterBepInExPluginRunner", throwOnError: false);
			MethodInfo update = runner?.GetMethod("Update", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
			if (update != null)
			{
				MethodInfo tick = typeof(ConfigZhPlugin).GetMethod(nameof(AutoTickPrefix), BindingFlags.Static | BindingFlags.NonPublic);
				_harmony.Patch(update, prefix: new HarmonyMethod(tick));
				_autoHooksInstalled = true;
			}
			else
			{
				LogErrorOnce("auto-tick-hook", "未找到配置界面刷新时机，离线自动翻译本次未挂钩。");
			}

			Type menuHost = assembly.GetType("BetterBepInEx.MenuHost", throwOnError: false);
			MethodInfo onGui = menuHost?.GetMethod("OnGUI", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
			if (onGui != null)
			{
				MethodInfo notice = typeof(ConfigZhPlugin).GetMethod(nameof(MenuHostOnGUIPostfix), BindingFlags.Static | BindingFlags.NonPublic);
				_harmony.Patch(onGui, postfix: new HarmonyMethod(notice));
			}
			string exe = TranslatorPath();
			if (!string.IsNullOrEmpty(exe) && File.Exists(exe))
				_log?.LogInfo(LogPrefix + "离线自动翻译组件已就绪：" + exe);
			else
				_log?.LogWarning(LogPrefix + "未找到离线自动翻译组件 " + AutoTranslatorName + "；内置完整词库仍会生效，未匹配的新文本保留英文。");
		}
		catch (Exception ex)
		{
			LogErrorOnce("auto-hook", "安装离线自动翻译挂钩失败（内置完整词库仍生效）：" + ex.Message);
		}
	}

	private static void SetNotice(string text, float seconds)
	{
		_noticeText = text;
		try
		{
			_noticeUntil = UnityEngine.Time.realtimeSinceStartup + seconds;
		}
		catch
		{
			_noticeUntil = float.MaxValue;
		}
	}

	private static void MenuHostOnGUIPostfix()
	{
		try
		{
			if (string.IsNullOrEmpty(_noticeText)) return;
			if (UnityEngine.Time.realtimeSinceStartup > _noticeUntil)
			{
				_noticeText = null;
				return;
			}
			float width = Math.Min(700f, Math.Max(260f, UnityEngine.Screen.width - 40f));
			UnityEngine.Rect rect = new UnityEngine.Rect((UnityEngine.Screen.width - width) * 0.5f, 20f, width, 68f);
			UnityEngine.GUIStyle style = new UnityEngine.GUIStyle(UnityEngine.GUI.skin.box);
			style.wordWrap = true;
			style.alignment = UnityEngine.TextAnchor.MiddleCenter;
			style.fontSize = 19;
			style.normal.textColor = UnityEngine.Color.white;
			UnityEngine.GUI.depth = -2000;
			UnityEngine.GUI.Box(rect, _noticeText, style);
		}
		catch (Exception ex)
		{
			LogErrorOnce("notice-draw", "绘制配置汉化提示失败（不影响翻译）：" + ex.Message);
		}
	}

	private static void MaybeStartAutoTranslation()
	{
		try
		{
			if (Unknowns.Count == 0 || _autoRunning || _autoRebuilding) return;
			string exe = TranslatorPath();
			string modelDir = Path.Combine(_pluginDir ?? string.Empty, "models", "opus-mt-en-zh-ct2-int8");
			string glossary = Path.Combine(_pluginDir ?? string.Empty, "translator_assets", "glossary.tsv");
			if (string.IsNullOrEmpty(exe) || !File.Exists(exe) || !File.Exists(Path.Combine(modelDir, "model.bin")) || !File.Exists(glossary))
			{
				string message = "配置汉化：发现 " + Unknowns.Count + " 条新文本，但离线翻译组件缺失，已保留英文。";
				SetNotice(message, 20f);
				LogErrorOnce("auto-missing", message + "请确认 " + AutoTranslatorName + "、models 和 translator_assets 与 DLL 放在同一插件目录。");
				return;
			}

			StringBuilder request = new StringBuilder();
			foreach (KeyValuePair<string, string> unknown in Unknowns)
			{
				string kind64 = Convert.ToBase64String(Encoding.UTF8.GetBytes(unknown.Key));
				string source64 = Convert.ToBase64String(Encoding.UTF8.GetBytes(unknown.Value));
				request.Append(kind64).Append('\t').Append(source64).Append('\n');
			}
			string requestText = request.ToString();
			string key = Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(requestText)));
			if (string.Equals(_autoAttemptedKey, key, StringComparison.Ordinal)) return;
			_autoAttemptedKey = key;

			string requestPath = AutoPath("translations.request.tsv");
			string cachePath = AutoPath(AutoFileName);
			string statusPath = AutoPath("translations.status.json");
			File.WriteAllText(requestPath, requestText, new UTF8Encoding(false));
			if (File.Exists(statusPath)) File.Delete(statusPath);
			ProcessStartInfo psi = new ProcessStartInfo();
			psi.FileName = exe;
			psi.WorkingDirectory = _pluginDir;
			psi.UseShellExecute = false;
			psi.CreateNoWindow = true;
			psi.WindowStyle = ProcessWindowStyle.Hidden;
			psi.Arguments = "--request " + QuoteArg(requestPath) + " --cache " + QuoteArg(cachePath) +
				" --status " + QuoteArg(statusPath) + " --model " + QuoteArg(modelDir) + " --glossary " + QuoteArg(glossary);
			Process process = Process.Start(psi);
			if (process == null) throw new InvalidOperationException("Process.Start returned null");
			try { process.PriorityClass = ProcessPriorityClass.BelowNormal; } catch { }
			_autoProcess = process;
			_autoRunning = true;
			_autoRequestCount = Unknowns.Count;
			SetNotice("配置汉化：发现 " + _autoRequestCount + " 条新文本，正在后台离线翻译…", 20f);
			_log?.LogInfo(LogPrefix + "发现 " + _autoRequestCount + " 条新文本，已启动离线翻译后台进程（仅使用 CPU；配置值不变）。");
		}
		catch (Exception ex)
		{
			_autoRunning = false;
			_autoProcess = null;
			SetNotice("配置汉化：无法启动离线翻译，已保留英文。详情见日志。", 20f);
			LogErrorOnce("auto-start", "启动离线翻译失败（已保留英文）：" + ex);
		}
	}

	private static string QuoteArg(string value)
	{
		return "\"" + (value ?? string.Empty).Replace("\"", "\\\"") + "\"";
	}

	private static void AutoTickPrefix()
	{
		try
		{
			bool exited = false;
			if (_autoRunning)
			{
				Process process = _autoProcess;
				if (process == null)
				{
					_autoRunning = false;
				}
				else
				{
					process.Refresh();
					if (process.HasExited)
					{
						int code = process.ExitCode;
						try { process.Dispose(); } catch { }
						_autoProcess = null;
						_autoRunning = false;
						_autoExitBefore = _autoEntries;
						HandleAutoExit(code);
						// The child may have finished inside the control watcher's
						// half-second throttle window. Force one fresh metadata read
						// before rebuilding so the first refresh already uses the
						// finished auto dictionary rather than a stale in-memory one.
						if (_autoExitDone) _lastControlCheckTicks = 0;
						exited = true;
					}
				}
			}
			// The desktop manager writes plain TSV files while the game is open.
			// Poll metadata at a low rate and rebuild only when one actually changes.
			CheckExternalChanges();
			if (exited && _autoExitDone)
			{
				_autoExitDone = false;
				string statusText = _autoExitStatus ?? string.Empty;
				int total = ParseJsonInt(statusText, "total");
				int translated = ParseJsonInt(statusText, "translated");
				int retained = ParseJsonInt(statusText, "retained");
				int fallback = ParseJsonInt(statusText, "raw_fallbacks");
				int failedPlaceholders = ParseJsonInt(statusText, "placeholder_failures");
				_log?.LogInfo(LogPrefix + "离线自动翻译完成：本批 " + (_autoRequestCount > 0 ? _autoRequestCount : total) +
					" 条；词库由 " + _autoExitBefore + " 条增至 " + _autoEntries + " 条；新译 " + translated + "，保留技术名称 " + retained +
					"，整句回退 " + fallback + "，占位符回退 " + failedPlaceholders + "。");
			}
			if (_autoRebuildPending)
			{
				_autoRebuildPending = false;
				_autoRebuilding = true;
				try
				{
					RebuildWithAutoTranslations();
				}
				finally
				{
					_autoRebuilding = false;
				}
			}
		}
		catch (Exception ex)
		{
			_autoRunning = false;
			_autoRebuildPending = false;
			SetNotice("配置汉化：自动翻译刷新出错，已保留当前显示。详情见日志。", 20f);
			LogErrorOnce("auto-tick", "离线自动翻译刷新失败：" + ex);
		}
	}

	private static void HandleAutoExit(int exitCode)
	{
		string statusPath = AutoPath("translations.status.json");
		string statusText = string.Empty;
		try
		{
			if (File.Exists(statusPath)) statusText = File.ReadAllText(statusPath, Encoding.UTF8);
		}
		catch { }
		bool done = exitCode == 0 && Regex.IsMatch(statusText, "\"state\"\\s*:\\s*\"done\"");
		_autoExitDone = false;
		if (!done)
		{
			string error = ExtractJsonString(statusText, "error");
			if (string.IsNullOrEmpty(error)) error = "退出码 " + exitCode;
			_log?.LogWarning(LogPrefix + "离线自动翻译失败（已保留英文）：" + error);
			SetNotice("配置汉化：离线翻译失败，已保留英文。详情见日志。", 24f);
			return;
		}
		_autoExitStatus = statusText;
		_autoExitDone = true;
		_autoRebuildPending = true;
		SetNotice("配置汉化：新文本离线翻译完成，正在刷新界面…", 15f);
	}

	private static string ExtractJsonString(string json, string name)
	{
		Match m = Regex.Match(json, "\"" + Regex.Escape(name) + "\"\\s*:\\s*\"((?:\\\\.|[^\"\\\\])*)\"");
		if (!m.Success) return null;
		try { return Regex.Unescape(m.Groups[1].Value); } catch { return m.Groups[1].Value; }
	}

	private static int ParseJsonInt(string json, string name)
	{
		Match m = Regex.Match(json, "\"" + Regex.Escape(name) + "\"\\s*:\\s*(-?\\d+)");
		int value;
		return m.Success && int.TryParse(m.Groups[1].Value, out value) ? value : 0;
	}

	private static void RebuildWithAutoTranslations()
	{
		if (_autoModel == null || _autoBuildSettings == null || _autoBuildExtra == null || _autoBuildWithout == null)
		{
			_log?.LogWarning(LogPrefix + "自动翻译已写入词库，但本次没有保存到配置刷新参数；重开配置界面或重启游戏后显示中文。");
			return;
		}
		try
		{
			MethodInfo build = _autoModel.GetType().GetMethod("Build", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
			if (build == null) throw new MissingMethodException("SettingsModel.Build");
			build.Invoke(_autoModel, new object[] { _autoBuildSettings, _autoBuildExtra, _autoBuildWithout });
			_log?.LogInfo(LogPrefix + "自动翻译已刷新到配置界面；未匹配字段 " + Unknowns.Count + " 条（0 表示全部覆盖）。");
			if (Unknowns.Count == 0)
				SetNotice("配置汉化：新文本翻译完成，界面已刷新。", 12f);
			else
				SetNotice("配置汉化：已刷新，剩余 " + Unknowns.Count + " 条无法自动翻译，已保留英文。", 18f);
		}
		catch (Exception ex)
		{
			Exception root = (ex as TargetInvocationException)?.InnerException ?? ex;
			SetNotice("配置汉化：翻译已完成，但刷新配置界面失败；重开界面或重启游戏后生效。", 24f);
			LogErrorOnce("auto-rebuild", "翻译完成后的配置界面刷新失败：" + root);
		}
	}
}
