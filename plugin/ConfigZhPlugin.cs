using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using BepInEx;
using BepInEx.Logging;
using BepInEx.Unity.IL2CPP;
using ConfigurationManager;
using HarmonyLib;

namespace BetterBepInExZhConfig;

[BepInPlugin(PluginGuid, PluginName, PluginVersion)]
[BepInDependency(BetterBepInExGuid)]
public sealed partial class ConfigZhPlugin : BasePlugin
{
	public const string PluginGuid = "com.dsh.betterbepinex.configzh";
	public const string PluginName = "BetterBepInEx汉化";
    public const string PluginVersion = "1.0.261225.2";
	public const string BetterBepInExGuid = "com.mybutthasarash.betterbepinex";

	private const string LogPrefix = "[BetterBepInEx汉化] ";
	private const string ResourceName = "BetterBepInExZhConfig.translations.tsv";
	private static readonly Regex Han = new Regex("[\\u3400-\\u9FFF\\uF900-\\uFAFF]", RegexOptions.Compiled);

	// 四个显示层词典：设置分组、设置名称、设置说明、下拉选项的显示文本。
	private static readonly Dictionary<string, string> Sections = new Dictionary<string, string>(StringComparer.Ordinal);
	private static readonly Dictionary<string, string> Names = new Dictionary<string, string>(StringComparer.Ordinal);
	private static readonly Dictionary<string, string> Descriptions = new Dictionary<string, string>(StringComparer.Ordinal);
	private static readonly Dictionary<string, string> OptionLabels = new Dictionary<string, string>(StringComparer.Ordinal);

	// 仅由短标签组成的共享回退词库，供新模组复用已有通用词条。
	private static readonly Dictionary<string, string> SharedLabels = new Dictionary<string, string>(StringComparer.Ordinal);
	private static readonly HashSet<string> SharedConflicts = new HashSet<string>(StringComparer.Ordinal);
	private static readonly HashSet<string> LoggedOnce = new HashSet<string>(StringComparer.Ordinal);

	private static ManualLogSource _log;
	private static string _pluginDir;
	private static Harmony _harmony;
	private static int _userEntries;
	private static int _bundleEntries;

	// 每次 SettingsModel.Build 时重置的统计值。
	private static int _rowsSeen;
	private static int _rowsTranslated;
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
	private static readonly List<KeyValuePair<string, string>> Unknowns = new List<KeyValuePair<string, string>>();
	private static readonly HashSet<string> UnknownKeys = new HashSet<string>(StringComparer.Ordinal);

	public override void Load()
	{
		_log = Log;
		try
		{
			_pluginDir = ResolvePluginDirectory();
			_bundleEntries = LoadEmbeddedTranslations();
			if (_bundleEntries == 0)
			{
				LogErrorOnce("empty-bundle", "未加载到内置词库，完整版未安装。请确认 DLL 与内嵌资源来自同一发布包。");
				return;
			}

			LoadAutoTranslations();
			LoadUserTranslations();
			LoadDisabledModules();
			BuildSharedLabels();
			Log.LogInfo(LogPrefix + "内置词库：分组 " + Sections.Count + "，名称 " + Names.Count + "，说明 " + Descriptions.Count + "，选项 " + OptionLabels.Count + "；离线自动词库 " + _autoEntries + " 条；用户补充 " + _userEntries + " 条；通用回退标签 " + SharedLabels.Count + " 条。");
			Log.LogInfo(LogPrefix + "管理器联动：当前停用 " + DisabledPlugins.Count + " 个模组的显示汉化。");

			Type modelType = null;
			foreach (Assembly assembly in AppDomain.CurrentDomain.GetAssemblies())
			{
				if (assembly.GetName().Name == "BetterBepInEx")
				{
					modelType = assembly.GetType("BetterBepInEx.SettingsModel", throwOnError: false);
					break;
				}
			}
			if (modelType == null)
			{
				LogErrorOnce("no-model-type", "未找到已加载的 BetterBepInEx.SettingsModel，完整版未安装。");
				return;
			}

			MethodInfo target = modelType.GetMethod("MakeRow", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
			if (target == null || target.GetParameters().Length != 2 || target.ReturnType.FullName != "BetterBepInEx.Row")
			{
				LogErrorOnce("bad-target", "SettingsModel.MakeRow 的签名与当前 BetterBepInEx 不匹配，完整版未安装。");
				return;
			}

			MethodInfo prefix = typeof(ConfigZhPlugin).GetMethod(nameof(MakeRowPrefix), BindingFlags.Static | BindingFlags.NonPublic);
			MethodInfo postfix = typeof(ConfigZhPlugin).GetMethod(nameof(MakeRowPostfix), BindingFlags.Static | BindingFlags.NonPublic);
			_harmony = new Harmony(PluginGuid);
			_harmony.Patch(target, prefix: new HarmonyMethod(prefix), postfix: new HarmonyMethod(postfix));

			// Build 的 postfix 用来在整批设置扫描完后打印一次可核对的覆盖汇总。
			try
			{
				MethodInfo build = modelType.GetMethod("Build", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
				if (build != null && build.GetParameters().Length == 3 && build.ReturnType == typeof(void))
				{
					MethodInfo buildPrefix = typeof(ConfigZhPlugin).GetMethod(nameof(BuildPrefix), BindingFlags.Static | BindingFlags.NonPublic);
					MethodInfo buildPostfix = typeof(ConfigZhPlugin).GetMethod(nameof(BuildPostfix), BindingFlags.Static | BindingFlags.NonPublic);
					_harmony.Patch(build, prefix: new HarmonyMethod(buildPrefix), postfix: new HarmonyMethod(buildPostfix));
				}
			}
			catch (Exception ex)
			{
				LogErrorOnce("build-hook", "已安装显示层补丁，但未能挂钩 Build 汇总（不影响翻译）：" + ex.Message);
			}
			InitializeAutoTranslation(modelType);
			InitializeControlWatcher();

			Log.LogInfo(LogPrefix + "已安装全范围显示层补丁：仅替换配置界面的分组、名称、说明和下拉显示，不修改配置值。");
		}
		catch (Exception ex)
		{
			LogErrorOnce("load-failed", "加载失败，原菜单保持原样：" + ex);
		}
	}

	private static string ResolvePluginDirectory()
	{
		try
		{
			string location = typeof(ConfigZhPlugin).Assembly.Location;
			if (!string.IsNullOrEmpty(location))
			{
				return Path.GetDirectoryName(location);
			}
		}
		catch
		{
		}
		try
		{
			return Path.Combine(Paths.PluginPath, "XymphonyBepInEx.ConfigZh");
		}
		catch
		{
			return null;
		}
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
						string kind = parts[0];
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
					_log?.LogWarning(LogPrefix + "translations.user.tsv 第 " + lineNo + " 行的 kind=" + parts[0] + " 无效（应为 name/section/description/option），已跳过。");
				}
			}
			_log?.LogInfo(LogPrefix + "已读取用户补充词库 " + loaded + " 条：" + path);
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

		// 新模组的新文本若只是复用了现有通用短标签，也可直接命中，
		// 不需要等作者为它新增一条词典。长说明不参与这种回退，避免误译。
		if ((kind == "name" || kind == "section" || kind == "option") && trimmed.Length <= 80)
		{
			if (SharedLabels.TryGetValue(trimmed, out translation)) return true;
		}
		return false;
	}

	private static void BuildPrefix(object __instance, IEnumerable<SettingEntryBase> settings, IEnumerable<SettingEntryBase> extra, IEnumerable<PluginInfo> withoutSettings)
	{
		CaptureBuildArguments(__instance, settings, extra, withoutSettings);
		_rowsSeen = 0;
		_rowsTranslated = 0;
		_fieldsCandidates = 0;
		_fieldsMatched = 0;
		_fieldsTranslated = 0;
		_fieldsRetained = 0;
		_fieldsAlreadyHan = 0;
		_fieldsEmpty = 0;
		_fieldsUnmatched = 0;
		_optionsCandidates = 0;
		_optionsMatched = 0;
		_optionsTranslated = 0;
		_optionsRetained = 0;
		_optionsAlreadyHan = 0;
		_optionsEmpty = 0;
		_optionsUnmatched = 0;
		Unknowns.Clear();
		UnknownKeys.Clear();
	}

	private static void BuildPostfix()
	{
		if (_rowsSeen == 0) return;
		MaybeStartAutoTranslation();
		try
		{
			string summary = string.Format(
				CultureInfo.InvariantCulture,
				"{0}全量汇总：设置 {1} 行；名称/分组/说明非中文原文 {2} 条，词典覆盖 {3}（译文替换 {4}，保留缩写或专名 {5}），原本已是中文 {6}，空值 {7}，未匹配 {8}；下拉选项非中文 {9} 条，词典覆盖 {10}（译文替换 {11}，保留原值 {12}），原本已是中文 {13}，空值 {14}，未匹配 {15}；有显示改动的设置行 {16}。",
				LogPrefix, _rowsSeen, _fieldsCandidates, _fieldsMatched, _fieldsTranslated, _fieldsRetained,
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
				_log?.LogWarning(LogPrefix + "检测到 " + Unknowns.Count + " 条未收录的新文本（保持原文）。示例：" + examples);
				WritePendingFile();
			}
		}
		catch (Exception ex)
		{
			LogErrorOnce("summary", "打印汉化汇总失败：" + ex.Message);
			_log?.LogInfo(LogPrefix + "汉化汇总（简化）：设置行 " + _rowsSeen + "，未匹配字段 " + _fieldsUnmatched + "，未匹配选项 " + _optionsUnmatched + "。");
		}
	}

	private static void MakeRowPrefix(SettingEntryBase setting)
	{
		try
		{
			if (setting == null) return;
			if (ApplyModuleGate(setting)) return;
			_rowsSeen++;
			bool changed = false;

			string localizedName;
			if (TryLocalizeField("name", setting.DispName, out localizedName))
			{
				SetSettingText(setting, "DispName", localizedName);
				changed = true;
				if (LoggedOnce.Add("first-name"))
				{
					_log?.LogInfo(LogPrefix + "首次翻译设置名称：" + Compact(setting.DispName ?? string.Empty, 100));
				}
			}

			string localizedSection;
			if (TryLocalizeField("section", setting.Category, out localizedSection))
			{
				SetSettingText(setting, "Category", localizedSection);
				changed = true;
				if (LoggedOnce.Add("first-section"))
				{
					_log?.LogInfo(LogPrefix + "首次翻译设置分组：" + Compact(setting.Category ?? string.Empty, 100));
				}
			}

			string localizedDescription;
			if (TryLocalizeField("description", setting.Description, out localizedDescription))
			{
				SetSettingText(setting, "Description", localizedDescription);
				changed = true;
			}

			if (changed) _rowsTranslated++;
		}
		catch (Exception ex)
		{
			LogErrorOnce("prefix-" + (setting?.PluginInfo?.GUID ?? "unknown"), "翻译设置时出错，保留原文：" + ex);
		}
	}

	private static void MakeRowPostfix(SettingEntryBase setting, object __result)
	{
		try
		{
			if (__result == null) return;
			if (IsPluginDisabled(setting)) return;
			FieldInfo labelsField = __result.GetType().GetField("OptionLabels", BindingFlags.Instance | BindingFlags.Public);
			Array labels = labelsField?.GetValue(__result) as Array;
			if (labels == null) return;

			for (int i = 0; i < labels.Length; i++)
			{
				object label = labels.GetValue(i);
				if (label == null)
				{
					_optionsEmpty++;
					continue;
				}
				PropertyInfo textProperty = label.GetType().GetProperty("text", BindingFlags.Instance | BindingFlags.Public);
				string originalLabel = textProperty?.GetValue(label) as string;
				if (string.IsNullOrEmpty(originalLabel))
				{
					_optionsEmpty++;
					continue;
				}
				if (Han.IsMatch(originalLabel))
				{
					_optionsAlreadyHan++;
					continue;
				}
				_optionsCandidates++;
				string localizedLabel;
				if (TryLookup("option", originalLabel, out localizedLabel) && !string.IsNullOrEmpty(localizedLabel))
				{
					_optionsMatched++;
					if (string.Equals(localizedLabel, originalLabel, StringComparison.Ordinal))
					{
						_optionsRetained++;
						continue;
					}
					textProperty.SetValue(label, localizedLabel);
					_optionsTranslated++;
					if (LoggedOnce.Add("first-option:" + originalLabel))
					{
						_log?.LogInfo(LogPrefix + "首次翻译下拉选项：" + Compact(originalLabel, 80) + " → " + Compact(localizedLabel, 80) + "（底层值不变）");
					}
				}
				else
				{
					_optionsUnmatched++;
					RecordUnknown("option", originalLabel);
				}
			}
		}
		catch (Exception ex)
		{
			LogErrorOnce("postfix-" + (setting?.PluginInfo?.GUID ?? "unknown"), "翻译下拉选项时出错，保留原文：" + ex.Message);
		}
	}

	// 返回 true 时 localized 是应写回的显示文本；匹配到原样保留的专名时返回 false。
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
		if (!TryLookup(kind, original, out translation) || translation == null)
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

	private static void RecordUnknown(string kind, string original)
	{
		string key = kind + "\u001f" + original;
		if (UnknownKeys.Add(key))
		{
			Unknowns.Add(new KeyValuePair<string, string>(kind, original));
		}
	}

	private static void WritePendingFile()
	{
		if (string.IsNullOrEmpty(_pluginDir)) return;
		string path = Path.Combine(_pluginDir, "translations.pending.tsv");
		try
		{
			string header1 = "# BetterBepInEx ConfigZh 未收录文本。填写第三列后另存为 translations.user.tsv 即可在下次启动生效。";
			string header2 = "# kind<TAB>原文<TAB>中文；原文里的制表符、换行、反斜杠请写成 \\t \\n \\\\。kind 为 name/section/description/option。";
			HashSet<string> existing = new HashSet<string>(StringComparer.Ordinal);
			bool exists = File.Exists(path);
			if (exists)
			{
				foreach (string oldLine in File.ReadAllLines(path, Encoding.UTF8))
				{
					if (oldLine.Length > 0 && oldLine[0] != '#') existing.Add(oldLine);
				}
			}
			StringBuilder sb = new StringBuilder();
			if (!exists)
			{
				sb.AppendLine(header1);
				sb.AppendLine(header2);
			}
			int added = 0;
			foreach (KeyValuePair<string, string> pair in Unknowns)
			{
				string row = pair.Key + "\t" + EscapeUser(pair.Value) + "\t";
				if (existing.Add(row))
				{
					sb.AppendLine(row);
					added++;
				}
			}
			if (added == 0)
			{
				_log?.LogInfo(LogPrefix + "未匹配的新文本此前都已记录在 " + path + "，此次未新增。");
				return;
			}
			if (exists)
			{
				sb.Insert(0, Environment.NewLine);
				File.AppendAllText(path, sb.ToString(), new UTF8Encoding(false));
			}
			else
			{
				File.WriteAllText(path, sb.ToString(), new UTF8Encoding(false));
			}
			_log?.LogWarning(LogPrefix + "新增 " + added + " 条未匹配文本到 " + path + "；填写第三列后另存为 translations.user.tsv。");
		}
		catch (Exception ex)
		{
			_log?.LogWarning(LogPrefix + "写未匹配文本清单失败：" + ex.Message);
		}
	}

	private static string EscapeUser(string value)
	{
		StringBuilder sb = new StringBuilder(value.Length + 16);
		foreach (char c in value)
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
		StringBuilder sb = new StringBuilder(value.Length);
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
			else
			{
				sb.Append(c);
			}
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
		if (field == null)
		{
			throw new MissingMemberException("SettingEntryBase", propertyName);
		}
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
		if (LoggedOnce.Add("error:" + key))
		{
			_log?.LogError(LogPrefix + message);
		}
	}
}
