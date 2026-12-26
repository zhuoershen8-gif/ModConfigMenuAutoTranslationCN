using System;
using System.Collections.Generic;

namespace XymphonyConfigManagerZh;

// Strings that come from ConfigurationManager itself rather than from a
// ConfigEntry. They are translated at the IMGUI boundary; config names,
// sections, descriptions and dropdown values come from translations.tsv.
internal static class UiTranslations
{
	private static readonly Dictionary<string, string> Exact = Build();

	private static Dictionary<string, string> Build()
	{
		Dictionary<string, string> d = new Dictionary<string, string>(StringComparer.Ordinal);
		d["Plugin / mod settings"] = "插件 / 模组设置";
		d["Normal settings"] = "常规设置";
		d["Keyboard shortcuts"] = "快捷键";
		d["Advanced settings"] = "高级设置";
		d["Debug info"] = "调试信息";
		d["Open Log"] = "打开日志";
		d["Close"] = "关闭";
		d["Search: "] = "搜索：";
		d["Clear"] = "清除";
		d["Expand All"] = "全部展开";
		d["Collapse All"] = "全部折叠";
		d["Plugins with no options available: "] = "以下插件没有可配置选项：";
		d["Tip: Click plugin names to expand. Click setting and group names to see their descriptions."] = "提示：点击插件名称可展开，点击设置名称或分组名称可查看说明。";
		d["Tip: You can drag this window to move it. It will stay open while you interact with the game."] = "提示：拖动窗口可调整位置；与游戏交互时窗口仍会保持打开。";
		d["URL"] = "网址";
		d["Failed to draw this field, check log for details."] = "无法绘制此设置项，请查看日志了解详情。";
		d["Reset"] = "重置";
		d["Enabled"] = "已启用";
		d["Disabled"] = "已禁用";
		d["NULL"] = "空值";
		d["Press any key"] = "请按任意键";
		d["Cancel"] = "取消";
		d["Set..."] = "设置…";
		d["Set the key by pressing any key on your keyboard."] = "在键盘上按下任意键即可设置。";
		d["Press any key combination"] = "请按任意组合键";
		d["Hex"] = "十六进制";
		return d;
	}

	public static string Translate(string text)
	{
		if (string.IsNullOrEmpty(text)) return text;
		string translated;
		return Exact.TryGetValue(text, out translated) ? translated : text;
	}
}
