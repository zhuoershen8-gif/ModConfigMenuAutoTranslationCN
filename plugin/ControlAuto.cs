using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using ConfigurationManager;
using HarmonyLib;
using UnityEngine;

namespace XymphonyConfigManagerZh;

public sealed partial class ConfigZhPlugin
{
	private const string AutoFileName = "translations.auto.tsv";
	private const string AutoTranslatorName = "ConfigZhTranslator.exe";
	private const string DisabledFileName = "mods.disabled.tsv";
	private static readonly HashSet<string> DisabledPlugins = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
	private static string _lastUserStamp = string.Empty;
	private static string _lastAutoStamp = string.Empty;
	private static string _lastDisabledStamp = string.Empty;
	private static long _lastControlCheckTicks;
	private static object _currentManager;
	private static Process _autoProcess;
	private static bool _autoRunning;
	private static bool _autoRebuildPending;
	private static bool _autoExitDone;
	private static string _autoExitStatus;
	private static int _autoExitBefore;
	private static int _autoAttemptCount;
	private static string _autoAttemptedKey;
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

	private static bool TranslatorAvailable()
	{
		string exe = TranslatorPath();
		string model = Path.Combine(_pluginDir ?? string.Empty, "models", "opus-mt-en-zh-ct2-int8", "model.bin");
		string glossary = Path.Combine(_pluginDir ?? string.Empty, "translator_assets", "glossary.tsv");
		return !string.IsNullOrEmpty(exe) && File.Exists(exe) && File.Exists(model) && File.Exists(glossary);
	}

	private static void LoadAutoTranslations()
	{
		_autoEntries = 0;
		string path = AutoPath(AutoFileName);
		if (string.IsNullOrEmpty(path) || !File.Exists(path)) return;
		try
		{
			int lineNo = 0;
			foreach (string raw in File.ReadAllLines(path, Encoding.UTF8))
			{
				lineNo++;
				string line = raw.TrimStart('\uFEFF');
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

	private static void LoadDisabledModules()
	{
		DisabledPlugins.Clear();
		string path = AutoPath(DisabledFileName);
		if (string.IsNullOrEmpty(path) || !File.Exists(path))
		{
			LoggedOnce.Remove("disabled-read");
			return;
		}
		try
		{
			foreach (string raw in File.ReadAllLines(path, Encoding.UTF8))
			{
				string line = raw.Trim().TrimStart('\uFEFF');
				if (line.Length == 0 || line[0] == '#') continue;
				DisabledPlugins.Add(line);
			}
			_log?.LogInfo(LogPrefix + "已读取模组显示开关：" + DisabledPlugins.Count + " 个模组停用汉化（" + path + "）。");
		}
		catch (Exception ex)
		{
			DisabledPlugins.Clear();
			_log?.LogWarning(LogPrefix + "读取模组开关失败，所有内置词条仍正常显示：" + ex.Message);
		}
	}

	private static string GetPluginGuid(SettingEntryBase setting)
	{
		if (setting == null) return string.Empty;
		try
		{
			string guid = setting.PluginInfo?.GUID;
			if (!string.IsNullOrEmpty(guid)) return guid;
		}
		catch { }
		try
		{
			string guid = setting.PluginInstance?.Metadata?.GUID;
			if (!string.IsNullOrEmpty(guid)) return guid;
		}
		catch { }
		return string.Empty;
	}

	private static bool IsPluginDisabled(SettingEntryBase setting)
	{
		if (DisabledPlugins.Count == 0) return false;
		string guid = GetPluginGuid(setting);
		return !string.IsNullOrEmpty(guid) && DisabledPlugins.Contains(guid);
	}

	private static string FileStamp(string path)
	{
		try
		{
			if (string.IsNullOrEmpty(path) || !File.Exists(path)) return "missing";
			FileInfo info = new FileInfo(path);
			return info.Length.ToString() + ":" + info.LastWriteTimeUtc.Ticks.ToString();
		}
		catch { return "unreadable"; }
	}

	private static void InitializeControlWatch()
	{
		_lastUserStamp = FileStamp(AutoPath("translations.user.tsv"));
		_lastAutoStamp = FileStamp(AutoPath(AutoFileName));
		_lastDisabledStamp = FileStamp(AutoPath(DisabledFileName));
		_lastControlCheckTicks = 0;
		_log?.LogInfo(LogPrefix + "管理器联动：监视用户词库、离线词库与模组开关（500 毫秒节流，不写配置值）。");
	}

	private static void ReloadDictionaries()
	{
		Sections.Clear();
		Names.Clear();
		Descriptions.Clear();
		OptionLabels.Clear();
		SharedLabels.Clear();
		SharedConflicts.Clear();
		_userEntries = 0;
		_autoEntries = 0;
		_bundleEntries = LoadEmbeddedTranslations();
		LoadAutoTranslations();
		LoadUserTranslations();
		BuildSharedLabels();
		_autoAttemptedKey = null;
		_reloadCount++;
		_log?.LogInfo(LogPrefix + "词库已热重载（第 " + _reloadCount + " 次）：内置 " + _bundleEntries + " 条，自动 " + _autoEntries + " 条，用户 " + _userEntries + " 条；停用模组 " + DisabledPlugins.Count + " 个。");
	}

	private static void CheckExternalChanges()
	{
		long now = DateTime.UtcNow.Ticks;
		if (now - _lastControlCheckTicks < 5_000_000L) return;
		_lastControlCheckTicks = now;
		string userStamp = FileStamp(AutoPath("translations.user.tsv"));
		string autoStamp = FileStamp(AutoPath(AutoFileName));
		string disabledStamp = FileStamp(AutoPath(DisabledFileName));
		bool userChanged = !string.Equals(userStamp, _lastUserStamp, StringComparison.Ordinal);
		bool autoChanged = !string.Equals(autoStamp, _lastAutoStamp, StringComparison.Ordinal);
		bool disabledChanged = !string.Equals(disabledStamp, _lastDisabledStamp, StringComparison.Ordinal);
		_lastUserStamp = userStamp;
		_lastDisabledStamp = disabledStamp;
		if (!_autoRunning) _lastAutoStamp = autoStamp;
		else autoChanged = false;
		if (!userChanged && !autoChanged && !disabledChanged) return;
		_log?.LogInfo(LogPrefix + "检测到管理器文件变更：用户词库=" + userChanged + "，离线自动词库=" + autoChanged + "，模组开关=" + disabledChanged + "；准备刷新界面。");
		if (disabledChanged) LoadDisabledModules();
		if (userChanged || autoChanged) ReloadDictionaries();
		_autoRebuildPending = true;
	}

	private static void UpdatePrefix(object __instance)
	{
		try
		{
			_currentManager = __instance;
			AutoTick();
		}
		catch (Exception ex)
		{
			_autoRunning = false;
			_autoRebuildPending = false;
			LogErrorOnce("auto-tick", "刷新独立汉化界面失败：" + ex);
		}
	}

	private static bool IsManagerShowingWindow()
	{
		try
		{
			return _displayingWindow != null && _currentManager != null && (bool)_displayingWindow.GetValue(_currentManager, null);
		}
		catch { return false; }
	}

	private static void AutoTick()
	{
		bool exitedSuccessfully = false;
		if (_autoRunning)
		{
			Process process = _autoProcess;
			if (process == null)
			{
				_autoRunning = false;
			}
			else
			{
				try { process.Refresh(); }
				catch { }
				if (process.HasExited)
				{
					int code = process.ExitCode;
					try { process.Dispose(); } catch { }
					_autoProcess = null;
					_autoRunning = false;
					_autoExitBefore = _autoEntries;
					HandleAutoExit(code);
					if (_autoExitDone)
					{
						_lastControlCheckTicks = 0;
						exitedSuccessfully = true;
					}
				}
			}
		}
		CheckExternalChanges();
		if (exitedSuccessfully && _autoExitDone)
		{
			_autoExitDone = false;
			string statusText = _autoExitStatus ?? string.Empty;
			int total = ParseJsonInt(statusText, "total");
			int translated = ParseJsonInt(statusText, "translated");
			int retained = ParseJsonInt(statusText, "retained");
			int fallback = ParseJsonInt(statusText, "raw_fallbacks");
			int failedPlaceholders = ParseJsonInt(statusText, "placeholder_failures");
			_log?.LogInfo(LogPrefix + "离线自动翻译完成：本批 " + (_autoAttemptCount > 0 ? _autoAttemptCount : total) +
				" 条；词库由 " + _autoExitBefore + " 条增至 " + _autoEntries + " 条；新译 " + translated + "，保留技术名称 " + retained +
				"，整句回退 " + fallback + "，占位符回退 " + failedPlaceholders + "。");
		}
		if (!_autoRebuildPending) return;
		if (!IsManagerShowingWindow())
		{
			// The dictionaries (and/or disabled set) are already current. Opening
			// the window runs the original setter, which builds a fresh list.
			_autoRebuildPending = false;
			return;
		}
		_autoRebuildPending = false;
		RebuildSettingList();
	}

	private static void RebuildSettingList()
	{
		try
		{
			ClearFieldCache();
			_buildSettingList.Invoke(_currentManager, null);
			_log?.LogInfo(LogPrefix + "汉化界面已热刷新；未匹配字段 " + Unknowns.Count + " 条（0 表示全部覆盖）。");
			if (Unknowns.Count == 0) SetNotice("配置汉化：界面已刷新。", 12f);
			else SetNotice("配置汉化：已刷新，剩余 " + Unknowns.Count + " 条保持英文，可在配置目录查看 translations.pending.tsv。", 18f);
		}
		catch (Exception ex)
		{
			Exception root = (ex as TargetInvocationException)?.InnerException ?? ex;
			SetNotice("配置汉化：词库已更新，但刷新菜单失败；关闭再打开 F12 或重进游戏即可生效。", 24f);
			LogErrorOnce("rebuild-setting-list", "热刷新 ConfigurationManager 菜单失败：" + root);
		}
	}

	private static void ClearFieldCache()
	{
		try
		{
			MethodInfo clear = AccessTools.Method(_fieldDrawerType, "ClearCache");
			if (clear != null) clear.Invoke(null, null);
		}
		catch (Exception ex)
		{
			LogErrorOnce("clear-cache", "清理下拉/颜色缓存失败（通常不影响显示刷新）：" + ex.Message);
		}
	}

	private static void MaybeStartAutoTranslation()
	{
		try
		{
			if (Unknowns.Count == 0 || _autoRunning) return;
			if (!TranslatorAvailable())
			{
				string missing = "配置汉化：发现 " + Unknowns.Count + " 条新文本，但离线翻译组件缺失，已保留英文。";
				SetNotice(missing, 20f);
				LogErrorOnce("auto-missing", missing + "请确认 AutoTranslator、models 和 translator_assets 与 DLL 位于同一插件目录。");
				return;
			}
			StringBuilder request = new StringBuilder();
			foreach (KeyValuePair<string, string> unknown in Unknowns)
			{
				request.Append(Convert.ToBase64String(Encoding.UTF8.GetBytes(unknown.Key))).Append('\t')
					.Append(Convert.ToBase64String(Encoding.UTF8.GetBytes(unknown.Value))).Append('\n');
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
			string modelDir = Path.Combine(_pluginDir, "models", "opus-mt-en-zh-ct2-int8");
			string glossary = Path.Combine(_pluginDir, "translator_assets", "glossary.tsv");
			ProcessStartInfo psi = new ProcessStartInfo
			{
				FileName = TranslatorPath(),
				WorkingDirectory = _pluginDir,
				UseShellExecute = false,
				CreateNoWindow = true,
				WindowStyle = ProcessWindowStyle.Hidden,
				Arguments = "--request " + QuoteArg(requestPath) + " --cache " + QuoteArg(cachePath) +
					" --status " + QuoteArg(statusPath) + " --model " + QuoteArg(modelDir) + " --glossary " + QuoteArg(glossary)
			};
			Process process = Process.Start(psi);
			if (process == null) throw new InvalidOperationException("Process.Start returned null");
			try { process.PriorityClass = ProcessPriorityClass.BelowNormal; } catch { }
			_autoProcess = process;
			_autoRunning = true;
			_autoAttemptCount = Unknowns.Count;
			SetNotice("配置汉化：发现 " + _autoAttemptCount + " 条新文本，正在后台离线翻译…", 20f);
			_log?.LogInfo(LogPrefix + "发现 " + _autoAttemptCount + " 条新文本，已启动离线翻译后台进程（仅使用 CPU；配置值不变）。");
		}
		catch (Exception ex)
		{
			_autoRunning = false;
			_autoProcess = null;
			SetNotice("配置汉化：无法启动离线翻译，已保留英文。详情见日志。", 20f);
			LogErrorOnce("auto-start", "启动离线翻译失败（已保留英文）：" + ex);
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

	private static string QuoteArg(string value)
	{
		return "\"" + (value ?? string.Empty).Replace("\"", "\\\"") + "\"";
	}

	private static string ExtractJsonString(string json, string name)
	{
		Match m = Regex.Match(json, "\"" + Regex.Escape(name) + "\"\\s*:\\s*\"((?:\\\\.|[^\"\\\\])*)\"");
		if (!m.Success) return null;
		try { return Regex.Unescape(m.Groups[1].Value); }
		catch { return m.Groups[1].Value; }
	}

	private static int ParseJsonInt(string json, string name)
	{
		Match m = Regex.Match(json, "\"" + Regex.Escape(name) + "\"\\s*:\\s*(-?\\d+)");
		int value;
		return m.Success && int.TryParse(m.Groups[1].Value, out value) ? value : 0;
	}

	private static void SetNotice(string text, float seconds)
	{
		_noticeText = text;
		try { _noticeUntil = Time.realtimeSinceStartup + seconds; }
		catch { _noticeUntil = float.MaxValue; }
	}

	private static void OnGuiPostfix()
	{
		try
		{
			if (string.IsNullOrEmpty(_noticeText) || !IsManagerShowingWindow()) return;
			if (Time.realtimeSinceStartup > _noticeUntil)
			{
				_noticeText = null;
				return;
			}
			float width = Math.Min(720f, Math.Max(280f, Screen.width - 40f));
			Rect rect = new Rect((Screen.width - width) * 0.5f, 20f, width, 68f);
			GUIStyle style = new GUIStyle(GUI.skin.box);
			style.wordWrap = true;
			style.alignment = TextAnchor.MiddleCenter;
			style.fontSize = 19;
			style.normal.textColor = Color.white;
			GUI.depth = -2000;
			GUI.Box(rect, _noticeText, style);
		}
		catch (Exception ex)
		{
			LogErrorOnce("notice-draw", "绘制配置汉化提示失败（不影响翻译）：" + ex.Message);
		}
	}
}
