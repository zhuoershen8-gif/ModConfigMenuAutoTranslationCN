using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using BepInEx;
using BepInEx.Logging;
using BepInEx.Unity.IL2CPP;
using ConfigurationManager;
using HarmonyLib;
using UnityEngine;

namespace XymphonyConfigManagerZh;

[BepInPlugin(PluginGuid, PluginName, PluginVersion)]
[BepInDependency("com.bepis.bepinex.configurationmanager")]
public sealed partial class ConfigZhPlugin : BasePlugin
{
	public const string PluginGuid = "com.dsh.xymphony.configmanager.zh";
	public const string PluginName = "Xymphony的BepInEx汉化";
    public const string PluginVersion = "1.0.261225.2";

	private const string LogPrefix = "[Xymphony汉化] ";
	private const string ResourceName = "XymphonyConfigManagerZh.translations.tsv";
	private const string PluginFolderName = "XymphonyBepInEx.ConfigZh";
	private static readonly Regex Han = new Regex("[\\u3400-\\u9FFF\\uF900-\\uFAFF]", RegexOptions.Compiled);

	private static readonly Dictionary<string, string> Sections = new Dictionary<string, string>(StringComparer.Ordinal);
	private static readonly Dictionary<string, string> Names = new Dictionary<string, string>(StringComparer.Ordinal);
	private static readonly Dictionary<string, string> Descriptions = new Dictionary<string, string>(StringComparer.Ordinal);
	private static readonly Dictionary<string, string> OptionLabels = new Dictionary<string, string>(StringComparer.Ordinal);
	private static readonly Dictionary<string, string> SharedLabels = new Dictionary<string, string>(StringComparer.Ordinal);
	private static readonly HashSet<string> SharedConflicts = new HashSet<string>(StringComparer.Ordinal);
	private static readonly HashSet<string> LoggedOnce = new HashSet<string>(StringComparer.Ordinal);
	private static readonly List<KeyValuePair<string, string>> Unknowns = new List<KeyValuePair<string, string>>();
	private static readonly HashSet<string> UnknownKeys = new HashSet<string>(StringComparer.Ordinal);

	private static ManualLogSource _log;
	private static string _pluginDir;
	private static Harmony _harmony;
	private static Type _cmType;
	private static Type _fieldDrawerType;
	private static MethodInfo _buildSettingList;
	private static PropertyInfo _displayingWindow;
	private static int _bundleEntries;
	private static int _userEntries;
	private static int _autoEntries;
	private static int _reloadCount;

	private static int _rowsSeen;
	private static int _rowsTranslated;
	private static int _rowsDisabled;
	private static int _fieldsCandidates;
	private static int _fieldsMatched;
	private static int _fieldsTranslated;
	private static int _fieldsRetained;
	private static int _fieldsAlreadyHan;
	private static int _fieldsEmpty;
	private static int _fieldsUnmatched;
	private static int _optionsCandidates;
	private static int _optionsMatched;
	private static int _optionsTranslated;
	private static int _optionsRetained;
	private static int _optionsAlreadyHan;
	private static int _optionsEmpty;
	private static int _optionsUnmatched;

	public override void Load()
	{
		_log = Log;
		try
		{
			_pluginDir = ResolvePluginDirectory();
			_bundleEntries = LoadEmbeddedTranslations();
			if (_bundleEntries == 0)
			{
				LogErrorOnce("empty-bundle", "未加载到内置词库。请确认发布包完整。");
				return;
			}

			LoadAutoTranslations();
			LoadUserTranslations();
			LoadDisabledModules();
			BuildSharedLabels();
			_log?.LogInfo(LogPrefix + "内置词库：分组 " + Sections.Count + "，名称 " + Names.Count + "，说明 " + Descriptions.Count + "，选项 " + OptionLabels.Count + "；离线自动词库 " + _autoEntries + " 条；用户覆盖 " + _userEntries + " 条；当前停用 " + DisabledPlugins.Count + " 个模组。");

			_cmType = AccessTools.TypeByName("ConfigurationManager.ConfigurationManager");
			_fieldDrawerType = AccessTools.TypeByName("ConfigurationManager.SettingFieldDrawer");
			if (_cmType == null)
			{
				LogErrorOnce("no-cm", "未找到 ConfigurationManager，独立汉化未启用。");
				return;
			}

			_harmony = new Harmony(PluginGuid);
			MethodInfo collect = AccessTools.Method(AccessTools.TypeByName("ConfigurationManager.SettingSearcher"), "CollectSettings");
			if (collect == null)
			{
				LogErrorOnce("no-collect", "ConfigurationManager.SettingSearcher.CollectSettings 不匹配，独立汉化未启用。");
				return;
			}
			_harmony.Patch(collect, postfix: new HarmonyMethod(typeof(ConfigZhPlugin).GetMethod(nameof(CollectSettingsPostfix), BindingFlags.Static | BindingFlags.NonPublic)));

			_buildSettingList = AccessTools.Method(_cmType, "BuildSettingList");
			_displayingWindow = _cmType.GetProperty("DisplayingWindow", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
			MethodInfo update = AccessTools.Method(_cmType, "Update");
			if (update == null)
			{
				LogErrorOnce("no-update", "ConfigurationManager.Update 不匹配，独立汉化未启用。");
				return;
			}
			_harmony.Patch(update, prefix: new HarmonyMethod(typeof(ConfigZhPlugin).GetMethod(nameof(UpdatePrefix), BindingFlags.Static | BindingFlags.NonPublic)));

			InstallUiPatches();
			InitializeControlWatch();
			Log.LogInfo(LogPrefix + "已启用 ConfigurationManager 19.0.0 独立显示层补丁（不依赖 BetterBepInEx；不修改任何配置值）。");
			_log?.LogInfo(LogPrefix + "离线自动翻译组件" + (TranslatorAvailable() ? "已就绪。" : "缺失，未匹配的新文本将保留英文。"));
		}
		catch (Exception ex)
		{
			LogErrorOnce("load-failed", "加载失败，原版菜单保持原样：" + ex);
		}
	}

	private static void InstallUiPatches()
	{
		MethodInfo transpiler = typeof(ConfigZhPlugin).GetMethod(nameof(TranslateUiLiterals), BindingFlags.Static | BindingFlags.NonPublic);
		bool enableTranspilers = !string.Equals(Environment.GetEnvironmentVariable("XYMPHONY_CM_UI_TRANSPILERS"), "0", StringComparison.Ordinal);
		string methodFilter = Environment.GetEnvironmentVariable("XYMPHONY_CM_UI_METHODS");
		// ConfigurationManager 19.0.0's large window-drawing methods are not safe
		// targets for a managed IL transpiler under IL2CPP (patching SettingsWindow
		// leaves the whole F12 panel blank). Keep the default to the small set that
		// has been verified in-game: the window title, tips, header controls and
		// the notice overlay. The environment variable is only for diagnostics.
		string[] defaultMethods = { "OnGUI", "DrawTips", "DrawWindowHeader", "OnGuiPostfix" };
		IEnumerable<string> requested = string.IsNullOrWhiteSpace(methodFilter) ? defaultMethods : methodFilter.Split(new[] { ',' }, StringSplitOptions.RemoveEmptyEntries).Select(x => x.Trim());
		HashSet<string> selected = enableTranspilers
			? new HashSet<string>(requested, StringComparer.OrdinalIgnoreCase)
			: new HashSet<string>(StringComparer.OrdinalIgnoreCase);
		bool Wanted(string methodName) => selected.Contains(methodName);
		foreach (string name in new[] { "OnGUI", "SettingsWindow", "DrawTips", "DrawWindowHeader", "DrawSinglePlugin", "DrawSingleSetting", "DrawDefaultButton" })
		{
			if (Wanted(name)) TryPatchTranspiler(_cmType, name, transpiler);
		}
		if (_fieldDrawerType != null)
		{
			foreach (string name in new[] { "DrawBoolField", "DrawKeyCode", "DrawKeyboardShortcut", "DrawColor" })
			{
				if (Wanted(name))
					TryPatchTranspiler(_fieldDrawerType, name, transpiler);
			}
			MethodInfo toGui = AccessTools.Method(_fieldDrawerType, "ObjectToGuiContent");
			if (toGui != null)
				_harmony.Patch(toGui, postfix: new HarmonyMethod(typeof(ConfigZhPlugin).GetMethod(nameof(OptionGuiPostfix), BindingFlags.Static | BindingFlags.NonPublic)));
		}
		MethodInfo onGui = AccessTools.Method(_cmType, "OnGUI");
		if (onGui != null && Wanted("OnGuiPostfix"))
			_harmony.Patch(onGui, postfix: new HarmonyMethod(typeof(ConfigZhPlugin).GetMethod(nameof(OnGuiPostfix), BindingFlags.Static | BindingFlags.NonPublic)));
	}

	private static void TryPatchTranspiler(Type type, string name, MethodInfo transpiler)
	{
		try
		{
			MethodInfo target = AccessTools.Method(type, name);
			if (target == null)
			{
				_log?.LogWarning(LogPrefix + "未找到可翻译的界面方法 " + type.Name + "." + name + "，该项保持英文。");
				return;
			}
			_harmony.Patch(target, transpiler: new HarmonyMethod(transpiler));
		}
		catch (Exception ex)
		{
			LogErrorOnce("ui-" + type.Name + "-" + name, "安装界面翻译补丁失败（" + name + "）：" + ex.Message);
		}
	}

	private static IEnumerable<CodeInstruction> TranslateUiLiterals(IEnumerable<CodeInstruction> instructions)
	{
		foreach (CodeInstruction instruction in instructions)
		{
			if (instruction.opcode == System.Reflection.Emit.OpCodes.Ldstr && instruction.operand is string text && !string.Equals(UiTranslations.Translate(text), text, StringComparison.Ordinal))
			{
				CodeInstruction load = new CodeInstruction(System.Reflection.Emit.OpCodes.Ldstr, text);
				load.labels.AddRange(instruction.labels);
				load.blocks.AddRange(instruction.blocks);
				yield return load;
				yield return new CodeInstruction(System.Reflection.Emit.OpCodes.Call, typeof(ConfigZhPlugin).GetMethod(nameof(UiTranslateForPatch), BindingFlags.Static | BindingFlags.NonPublic));
			}
			else
			{
				yield return instruction;
			}
		}
	}

	private static string UiTranslateForPatch(string original)
	{
		return UiTranslations.Translate(original);
	}

	private static void OptionGuiPostfix(GUIContent __result)
	{
		try
		{
			if (__result == null) return;
			string original = __result.text;
			if (string.IsNullOrEmpty(original) || Han.IsMatch(original)) return;
			string localized;
			if (TryLookup("option", original, out localized) && !string.IsNullOrEmpty(localized) && !string.Equals(localized, original, StringComparison.Ordinal))
			{
				__result.text = localized;
				if (LoggedOnce.Add("option-gui:" + original))
					_log?.LogInfo(LogPrefix + "首次翻译下拉选项：" + Compact(original, 80) + " → " + Compact(localized, 80) + "（底层值不变）");
			}
		}
		catch (Exception ex)
		{
			LogErrorOnce("option-gui", "翻译下拉选项失败，保留英文：" + ex.Message);
		}
	}

	private static string ResolvePluginDirectory()
	{
		try
		{
			string location = typeof(ConfigZhPlugin).Assembly.Location;
			if (!string.IsNullOrEmpty(location)) return Path.GetDirectoryName(location);
		}
		catch { }
		try { return Path.Combine(Paths.PluginPath, PluginFolderName); }
		catch { return null; }
	}

	private static int LoadEmbeddedTranslations()
	{
		int count = 0;
		Assembly asm = typeof(ConfigZhPlugin).Assembly;
		using (Stream stream = asm.GetManifestResourceStream(ResourceName))
		{
			if (stream == null)
			{
				LogErrorOnce("resource-missing", "内嵌词库资源缺失：" + ResourceName);
				return 0;
			}
			using (StreamReader reader = new StreamReader(stream, new UTF8Encoding(false), detectEncodingFromByteOrderMarks: true))
			{
				string line;
				int lineNo = 0;
				while ((line = reader.ReadLine()) != null)
				{
					lineNo++;
					if (line.Length == 0) continue;
					string[] parts = line.Split('\t');
					if (parts.Length != 3)
					{
						LogErrorOnce("bundle-format-" + lineNo, "内置词库第 " + lineNo + " 行格式错误。");
						continue;
					}
					try
					{
						string kind = parts[0].Trim().ToLowerInvariant();
						string original = Encoding.UTF8.GetString(Convert.FromBase64String(parts[1]));
						string translation = Encoding.UTF8.GetString(Convert.FromBase64String(parts[2]));
						if (AddEntry(kind, original, translation)) count++;
					}
					catch (Exception ex)
					{
						LogErrorOnce("bundle-decode-" + lineNo, "内置词库第 " + lineNo + " 行解码失败：" + ex.Message);
					}
				}
			}
		}
		return count;
	}

	private static void LoadUserTranslations()
	{
		if (string.IsNullOrEmpty(_pluginDir)) return;
		_userEntries = 0;
		string path = Path.Combine(_pluginDir, "translations.user.tsv");
		if (!File.Exists(path)) return;
		try
		{
			int lineNo = 0;
			int loaded = 0;
			foreach (string rawLine in File.ReadAllLines(path, Encoding.UTF8))
			{
				lineNo++;
				string line = rawLine.TrimStart('\uFEFF');
				if (line.Length == 0 || line[0] == '#') continue;
				string[] parts = line.Split('\t');
				if (parts.Length != 3)
				{
					_log?.LogWarning(LogPrefix + "translations.user.tsv 第 " + lineNo + " 行不是 3 列，已跳过。");
					continue;
				}
				string kind = parts[0].Trim().ToLowerInvariant();
				string original = UnescapeUser(parts[1]);
				string translation = UnescapeUser(parts[2]);
				if (original.Length == 0 || translation.Length == 0)
				{
					_log?.LogWarning(LogPrefix + "translations.user.tsv 第 " + lineNo + " 行有空字段，已跳过。");
					continue;
				}
				if (AddEntry(kind, original, translation))
				{
					loaded++;
					_userEntries++;
				}
				else
				{
					_log?.LogWarning(LogPrefix + "translations.user.tsv 第 " + lineNo + " 行的 kind=" + parts[0] + " 无效，已跳过。");
				}
			}
			_log?.LogInfo(LogPrefix + "已读取用户补充/纠错词库 " + loaded + " 条：" + path);
		}
		catch (Exception ex)
		{
			_log?.LogWarning(LogPrefix + "读取 translations.user.tsv 失败，忽略用户补充词库：" + ex.Message);
		}
	}

	private static bool AddEntry(string kind, string original, string translation)
	{
		Dictionary<string, string> dict;
		switch (kind)
		{
			case "section": dict = Sections; break;
			case "name": dict = Names; break;
			case "description": dict = Descriptions; break;
			case "option": dict = OptionLabels; break;
			default: return false;
		}
		if (string.IsNullOrEmpty(original)) return false;
		dict[original] = translation ?? string.Empty;
		return true;
	}

	private static void BuildSharedLabels()
	{
		SharedLabels.Clear();
		SharedConflicts.Clear();
		AddShared(OptionLabels);
		AddShared(Names);
		AddShared(Sections);
	}

	private static void AddShared(Dictionary<string, string> source)
	{
		foreach (KeyValuePair<string, string> pair in source)
		{
			if (string.Equals(pair.Key, pair.Value, StringComparison.Ordinal) || !Han.IsMatch(pair.Value ?? string.Empty)) continue;
			if (SharedConflicts.Contains(pair.Key)) continue;
			string existing;
			if (SharedLabels.TryGetValue(pair.Key, out existing))
			{
				if (!string.Equals(existing, pair.Value, StringComparison.Ordinal))
				{
					SharedLabels.Remove(pair.Key);
					SharedConflicts.Add(pair.Key);
				}
			}
			else
			{
				SharedLabels[pair.Key] = pair.Value;
			}
		}
	}

	private static Dictionary<string, string> DictionaryFor(string kind)
	{
		switch (kind)
		{
			case "section": return Sections;
			case "name": return Names;
			case "description": return Descriptions;
			case "option": return OptionLabels;
			default: return null;
		}
	}

	private static bool TryLookup(string kind, string original, out string translation)
	{
		translation = null;
		if (string.IsNullOrEmpty(original)) return false;
		Dictionary<string, string> dict = DictionaryFor(kind);
		if (dict == null) return false;
		string key = (kind == "name") ? original.TrimStart('!') : original;
		if (dict.TryGetValue(key, out translation)) return true;
		string trimmed = key.Trim();
		if (!string.Equals(trimmed, key, StringComparison.Ordinal) && dict.TryGetValue(trimmed, out translation)) return true;
		if ((kind == "name" || kind == "section" || kind == "option") && trimmed.Length <= 80)
		{
			if (SharedLabels.TryGetValue(trimmed, out translation)) return true;
		}
		return false;
	}

	private static void CollectSettingsPostfix(ref IEnumerable<SettingEntryBase> results)
	{
		try
		{
			List<SettingEntryBase> list = results == null ? new List<SettingEntryBase>() : results.ToList();
			ResetBuildCounters();
			foreach (SettingEntryBase setting in list)
			{
				try { ProcessSetting(setting); }
				catch (Exception ex) { LogErrorOnce("process-" + GetPluginGuid(setting), "翻译设置时出错，保留原文：" + ex.Message); }
			}
			results = list;
			LogSummary();
			MaybeStartAutoTranslation();
		}
		catch (Exception ex)
		{
			LogErrorOnce("collect-postfix", "批处理设置翻译失败，原版菜单仍可使用：" + ex);
		}
	}

	private static void ResetBuildCounters()
	{
		_rowsSeen = _rowsTranslated = _rowsDisabled = 0;
		_fieldsCandidates = _fieldsMatched = _fieldsTranslated = _fieldsRetained = _fieldsAlreadyHan = _fieldsEmpty = _fieldsUnmatched = 0;
		_optionsCandidates = _optionsMatched = _optionsTranslated = _optionsRetained = _optionsAlreadyHan = _optionsEmpty = _optionsUnmatched = 0;
		Unknowns.Clear();
		UnknownKeys.Clear();
	}

	private static void ProcessSetting(SettingEntryBase setting)
	{
		if (setting == null) return;
		_rowsSeen++;
		if (IsPluginDisabled(setting))
		{
			_rowsDisabled++;
			return;
		}
		bool changed = false;
		string localized;
		if (TryLocalizeField("name", setting.DispName, out localized))
		{
			SetSettingText(setting, "DispName", localized);
			changed = true;
			if (LoggedOnce.Add("first-name")) _log?.LogInfo(LogPrefix + "首次翻译设置名称：" + Compact(localized, 100));
		}
		if (TryLocalizeField("section", setting.Category, out localized))
		{
			SetSettingText(setting, "Category", localized);
			changed = true;
			if (LoggedOnce.Add("first-section")) _log?.LogInfo(LogPrefix + "首次翻译设置分组：" + Compact(localized, 100));
		}
		if (TryLocalizeField("description", setting.Description, out localized))
		{
			SetSettingText(setting, "Description", localized);
			changed = true;
		}
		foreach (string option in EnumerateOriginalOptionLabels(setting)) EvaluateOption(option);
		if (changed) _rowsTranslated++;
	}

	private static IEnumerable<string> EnumerateOriginalOptionLabels(SettingEntryBase setting)
	{
		Type type = setting.SettingType;
		if (type == null) yield break;
		if (type.IsEnum)
		{
			Array values;
			try { values = Enum.GetValues(type); }
			catch { yield break; }
			foreach (object value in values)
			{
				string name = value == null ? string.Empty : value.ToString();
				if (string.IsNullOrEmpty(name)) continue;
				string label = name;
				try
				{
					FieldInfo field = type.GetField(name, BindingFlags.Public | BindingFlags.Static);
					DescriptionAttribute description = field == null ? null : field.GetCustomAttributes(typeof(DescriptionAttribute), false).OfType<DescriptionAttribute>().FirstOrDefault();
					label = description != null ? description.Description : ProperCase(name);
				}
				catch { label = name; }
				yield return label;
			}
			yield break;
		}
		object accepted = null;
		try { accepted = setting.AcceptableValues; } catch { }
		Array array = accepted as Array;
		if (array == null) yield break;
		foreach (object value in array)
			yield return value == null ? string.Empty : value.ToString();
	}

	private static string ProperCase(string value)
	{
		if (string.IsNullOrEmpty(value) || value.Length < 2) return value ?? string.Empty;
		string text = value.Substring(0, 1).ToUpperInvariant();
		for (int i = 1; i < value.Length; i++)
		{
			if (char.IsUpper(value[i])) text += " ";
			text += value[i];
		}
		return text;
	}

	private static void EvaluateOption(string original)
	{
		if (string.IsNullOrWhiteSpace(original))
		{
			_optionsEmpty++;
			return;
		}
		if (Han.IsMatch(original))
		{
			_optionsAlreadyHan++;
			return;
		}
		_optionsCandidates++;
		string translation;
		if (TryLookup("option", original, out translation) && !string.IsNullOrEmpty(translation))
		{
			_optionsMatched++;
			if (string.Equals(translation, original, StringComparison.Ordinal)) _optionsRetained++;
			else _optionsTranslated++;
		}
		else
		{
			_optionsUnmatched++;
			RecordUnknown("option", original);
		}
	}

	private static bool TryLocalizeField(string kind, string original, out string localized)
	{
		localized = null;
		if (string.IsNullOrWhiteSpace(original))
		{
			_fieldsEmpty++;
			return false;
		}
		if (Han.IsMatch(original))
		{
			_fieldsAlreadyHan++;
			return false;
		}
		_fieldsCandidates++;
		string translation;
		if (!TryLookup(kind, original, out translation) || string.IsNullOrEmpty(translation))
		{
			_fieldsUnmatched++;
			RecordUnknown(kind, original);
			return false;
		}
		_fieldsMatched++;
		if (string.Equals(translation, original, StringComparison.Ordinal))
		{
			_fieldsRetained++;
			return false;
		}
		_fieldsTranslated++;
		localized = translation;
		return true;
	}

	private static void LogSummary()
	{
		if (_rowsSeen == 0) return;
		string summary = string.Format(
			CultureInfo.InvariantCulture,
			"{0}全量汇总：设置 {1} 行（停用显示汉化 {2} 行）；名称/分组/说明非中文原文 {3} 条，词典覆盖 {4}（译文替换 {5}，保留缩写或专名 {6}），原本已是中文 {7}，空值 {8}，未匹配 {9}；下拉选项非中文 {10} 条，词典覆盖 {11}（译文替换 {12}，保留原值 {13}），原本已是中文 {14}，空值 {15}，未匹配 {16}；有显示改动的设置行 {17}。",
			LogPrefix, _rowsSeen, _rowsDisabled, _fieldsCandidates, _fieldsMatched, _fieldsTranslated, _fieldsRetained,
			_fieldsAlreadyHan, _fieldsEmpty, _fieldsUnmatched, _optionsCandidates, _optionsMatched,
			_optionsTranslated, _optionsRetained, _optionsAlreadyHan, _optionsEmpty, _optionsUnmatched, _rowsTranslated);
		_log?.LogInfo(summary);
		if (_fieldsUnmatched > 0 || _optionsUnmatched > 0)
		{
			StringBuilder examples = new StringBuilder();
			int shown = 0;
			foreach (KeyValuePair<string, string> unknown in Unknowns)
			{
				if (shown >= 12) break;
				if (shown > 0) examples.Append(" | ");
				examples.Append(unknown.Key).Append(": ").Append(Compact(unknown.Value, 120));
				shown++;
			}
			_log?.LogWarning(LogPrefix + "检测到 " + Unknowns.Count + " 条未收录的新文本（保持原文或等待离线补译）。示例：" + examples);
			WritePendingFile();
		}
	}

	private static void RecordUnknown(string kind, string original)
	{
		string key = kind + "\u001f" + original;
		if (UnknownKeys.Add(key)) Unknowns.Add(new KeyValuePair<string, string>(kind, original));
	}

	private static void WritePendingFile()
	{
		if (string.IsNullOrEmpty(_pluginDir)) return;
		string path = Path.Combine(_pluginDir, "translations.pending.tsv");
		try
		{
			const string header1 = "# Xymphony的BepInEx汉化 未收录文本。填写第三列后另存为 translations.user.tsv 即可覆盖。";
			const string header2 = "# kind<TAB>原文<TAB>中文；原文里的制表符、换行、反斜杠写成 \\t \\n \\\\。kind 为 name/section/description/option。";
			HashSet<string> existing = new HashSet<string>(StringComparer.Ordinal);
			bool exists = File.Exists(path);
			if (exists)
			{
				foreach (string oldLine in File.ReadAllLines(path, Encoding.UTF8))
					if (oldLine.Length > 0 && oldLine[0] != '#') existing.Add(oldLine);
			}
			int before = existing.Count;
			foreach (KeyValuePair<string, string> pair in Unknowns)
				existing.Add(pair.Key + "\t" + EscapeUser(pair.Value) + "\t");
			if (exists && existing.Count == before) return;
			StringBuilder sb = new StringBuilder();
			if (!exists)
			{
				sb.AppendLine(header1);
				sb.AppendLine(header2);
			}
			else
			{
				sb.AppendLine();
			}
			foreach (string row in existing) sb.AppendLine(row);
			File.WriteAllText(path, sb.ToString(), new UTF8Encoding(false));
		}
		catch (Exception ex)
		{
			_log?.LogWarning(LogPrefix + "写未匹配文本清单失败：" + ex.Message);
		}
	}

	private static string EscapeUser(string value)
	{
		StringBuilder sb = new StringBuilder((value ?? string.Empty).Length + 16);
		foreach (char c in value ?? string.Empty)
		{
			switch (c)
			{
				case '\\': sb.Append("\\\\"); break;
				case '\t': sb.Append("\\t"); break;
				case '\r': sb.Append("\\r"); break;
				case '\n': sb.Append("\\n"); break;
				default: sb.Append(c); break;
			}
		}
		return sb.ToString();
	}

	private static string UnescapeUser(string value)
	{
		StringBuilder sb = new StringBuilder((value ?? string.Empty).Length);
		value = value ?? string.Empty;
		for (int i = 0; i < value.Length; i++)
		{
			char c = value[i];
			if (c == '\\' && i + 1 < value.Length)
			{
				char n = value[++i];
				if (n == 'n') sb.Append('\n');
				else if (n == 'r') sb.Append('\r');
				else if (n == 't') sb.Append('\t');
				else if (n == '\\') sb.Append('\\');
				else { sb.Append('\\'); sb.Append(n); }
			}
			else sb.Append(c);
		}
		return sb.ToString();
	}

	private static void SetSettingText(SettingEntryBase setting, string propertyName, string value)
	{
		PropertyInfo property = typeof(SettingEntryBase).GetProperty(propertyName, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
		MethodInfo setter = property?.GetSetMethod(nonPublic: true);
		if (setter != null)
		{
			setter.Invoke(setting, new object[] { value });
			return;
		}
		FieldInfo field = typeof(SettingEntryBase).GetField("<" + propertyName + ">k__BackingField", BindingFlags.Instance | BindingFlags.NonPublic);
		if (field == null) throw new MissingMemberException("SettingEntryBase", propertyName);
		field.SetValue(setting, value);
	}

	private static string Compact(string value, int max)
	{
		if (string.IsNullOrEmpty(value)) return string.Empty;
		string s = value.Replace("\r", "\\r").Replace("\n", "\\n").Replace("\t", "\\t");
		return (s.Length <= max) ? s : (s.Substring(0, max) + "…");
	}

	private static void LogErrorOnce(string key, string message)
	{
		if (LoggedOnce.Add("error:" + key)) _log?.LogError(LogPrefix + message);
	}
}
