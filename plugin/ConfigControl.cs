using System;
using System.Collections.Generic;
using System.IO;
using ConfigurationManager;

namespace BetterBepInExZhConfig;

// 1.0.0: bridge between the native desktop manager and the F12 display layer.
// The manager writes only plain UTF-8 TSV files; the game remains offline.
public sealed partial class ConfigZhPlugin
{
	private const string DisabledModulesFileName = "mods.disabled.tsv";
	private const string UserTranslationsFileName = "translations.user.tsv";

	private sealed class OriginalFields
	{
		public string DispName;
		public string Category;
		public string Description;
	}

	private static readonly Dictionary<SettingEntryBase, OriginalFields> OriginalTexts = new Dictionary<SettingEntryBase, OriginalFields>();
	private static readonly HashSet<string> DisabledPlugins = new HashSet<string>(StringComparer.OrdinalIgnoreCase);
	private static bool _controlInitialized;
	private static long _lastControlCheckTicks;
	private static string _lastUserStamp = string.Empty;
	private static string _lastAutoStamp = string.Empty;
	private static string _lastDisabledStamp = string.Empty;
	private static int _controlReloadCount;

	private static string ControlPath(string fileName)
	{
		return string.IsNullOrEmpty(_pluginDir) ? null : Path.Combine(_pluginDir, fileName);
	}

	private static string GetPluginGuid(SettingEntryBase setting)
	{
		if (setting == null) return string.Empty;
		try
		{
			string guid = setting.PluginInfo?.GUID;
			if (!string.IsNullOrEmpty(guid)) return guid.Trim();
		}
		catch
		{
		}
		try
		{
			string guid = setting.PluginInstance?.Metadata?.GUID;
			return (guid ?? string.Empty).Trim();
		}
		catch
		{
			return string.Empty;
		}
	}

	private static bool IsPluginDisabled(SettingEntryBase setting)
	{
		string guid = GetPluginGuid(setting);
		return guid.Length != 0 && DisabledPlugins.Contains(guid);
	}

	private static void LoadDisabledModules()
	{
		DisabledPlugins.Clear();
		string path = ControlPath(DisabledModulesFileName);
		if (string.IsNullOrEmpty(path) || !File.Exists(path)) return;
		try
		{
			foreach (string rawLine in File.ReadAllLines(path, System.Text.Encoding.UTF8))
			{
				string line = rawLine.Trim().TrimStart('\uFEFF');
				if (line.Length == 0 || line[0] == '#') continue;
				DisabledPlugins.Add(line);
			}
		}
		catch (Exception ex)
		{
			_log?.LogWarning(LogPrefix + "读取模组显示开关失败，本次全部启用：" + ex.Message);
		}
	}

	// MakeRow mutates SettingEntryBase display fields in place. Keep the originals
	// so switching a module off (or correcting a user translation) can both undo
	// that mutation and rebuild the *original* row without restarting the game.
	private static bool ApplyModuleGate(SettingEntryBase setting)
	{
		if (setting == null) return false;
		OriginalFields original;
		if (!OriginalTexts.TryGetValue(setting, out original))
		{
			original = new OriginalFields
			{
				DispName = setting.DispName,
				Category = setting.Category,
				Description = setting.Description
			};
			OriginalTexts[setting] = original;
		}
		if (!IsPluginDisabled(setting)) return false;
		RestoreOriginalSetting(setting, original);
		return true;
	}

	private static void RestoreOriginalSetting(SettingEntryBase setting, OriginalFields original)
	{
		try
		{
			if (!string.Equals(setting.DispName, original.DispName, StringComparison.Ordinal))
				SetSettingText(setting, "DispName", original.DispName);
			if (!string.Equals(setting.Category, original.Category, StringComparison.Ordinal))
				SetSettingText(setting, "Category", original.Category);
			if (!string.Equals(setting.Description, original.Description, StringComparison.Ordinal))
				SetSettingText(setting, "Description", original.Description);
		}
		catch (Exception ex)
		{
			LogErrorOnce("restore-" + GetPluginGuid(setting), "恢复模组原文失败：" + ex.Message);
		}
	}

	private static void RestoreAllOriginalSettings()
	{
		foreach (KeyValuePair<SettingEntryBase, OriginalFields> pair in OriginalTexts)
			RestoreOriginalSetting(pair.Key, pair.Value);
	}

	private static void ReloadAllDictionaries()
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
		_controlReloadCount++;
		_log?.LogInfo(LogPrefix + "词库/开关已热重载（第 " + _controlReloadCount + " 次）：内置 " + _bundleEntries + " 条，自动 " + _autoEntries + " 条，用户 " + _userEntries + " 条；停用模组 " + DisabledPlugins.Count + " 个。");
	}

	private static string FileStamp(string path)
	{
		try
		{
			if (string.IsNullOrEmpty(path) || !File.Exists(path)) return "-";
			FileInfo info = new FileInfo(path);
			return info.Length.ToString(System.Globalization.CultureInfo.InvariantCulture) + ":" +
				info.LastWriteTimeUtc.Ticks.ToString(System.Globalization.CultureInfo.InvariantCulture);
		}
		catch
		{
			return "?";
		}
	}

	private static void InitializeControlWatcher()
	{
		_lastUserStamp = FileStamp(ControlPath(UserTranslationsFileName));
		_lastAutoStamp = FileStamp(ControlPath(AutoFileName));
		_lastDisabledStamp = FileStamp(ControlPath(DisabledModulesFileName));
		_lastControlCheckTicks = DateTime.UtcNow.Ticks;
		_controlInitialized = true;
	}

	// Called every frame from the existing BetterBepInEx runner prefix. Work is
	// throttled to twice per second and only reads file metadata, so the cost on
	// the normal path is tiny. Actual reload happens only when a stamp changes.
	private static void CheckExternalChanges()
	{
		if (!_controlInitialized) InitializeControlWatcher();
		long now = DateTime.UtcNow.Ticks;
		if (now - _lastControlCheckTicks < 5000000L) return;
		_lastControlCheckTicks = now;

		string userStamp = FileStamp(ControlPath(UserTranslationsFileName));
		string autoStamp = FileStamp(ControlPath(AutoFileName));
		string disabledStamp = FileStamp(ControlPath(DisabledModulesFileName));
		bool userChanged = !string.Equals(userStamp, _lastUserStamp, StringComparison.Ordinal);
		bool disabledChanged = !string.Equals(disabledStamp, _lastDisabledStamp, StringComparison.Ordinal);
		bool autoChanged = !string.Equals(autoStamp, _lastAutoStamp, StringComparison.Ordinal);
		_lastUserStamp = userStamp;
		_lastDisabledStamp = disabledStamp;
		if (_autoRunning)
		{
			// The child translator checkpoints its cache every few entries.
			// Ignore those intermediate writes without consuming their stamp:
			// after the child exits, the next check must see that the cache
			// changed and load the final result exactly once before rebuilding.
			autoChanged = false;
		}
		else
		{
			_lastAutoStamp = autoStamp;
		}
		if (!userChanged && !disabledChanged && !autoChanged) return;

		try
		{
			if (disabledChanged) LoadDisabledModules();
			if (userChanged || autoChanged)
			{
				RestoreAllOriginalSettings();
				ReloadAllDictionaries();
			}
			_autoRebuildPending = true;
			_log?.LogInfo(LogPrefix + "检测到管理器文件变更：用户词库=" + userChanged + "，自动词库=" + autoChanged + "，模组开关=" + disabledChanged + "；准备刷新界面。");
		}
		catch (Exception ex)
		{
			LogErrorOnce("control-reload", "联动热重载失败：" + ex);
		}
	}
}
