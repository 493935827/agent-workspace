// One mark for both themes: the mascot reads on light and dark surfaces.
export const OPENUI_LOGO = "/openui-logo.svg";

// Serial workbench starters (契约 §组件库 / AC-17)：恰 4 条中文场景，模拟 SNS-01 节点应答 AT 命令。
export const STARTERS = [
  {
    displayText: "连接识别",
    prompt:
      "列出工作台串口，配置并打开 COM3（115200 8N1），发送 AT 查询设备信息，用表格展示结果。",
  },
  {
    displayText: "采集波形",
    prompt: "COM3 已打开：采集 5 秒 ADC 遥测，用折线图展示波形并附采集报告。",
  },
  {
    displayText: "日志摘录",
    prompt: "展示最近的 TX/RX 日志摘录。",
  },
  {
    displayText: "重启确认",
    prompt: "我想重启 SNS-01：发送 AT+RESET。高风险操作请先向我确认。",
  },
];
