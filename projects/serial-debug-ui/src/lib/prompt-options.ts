import { promptOptions as base } from "@openuidev/intelligent-ui-library";
import type { PromptOptions } from "@openuidev/react-lang";

/**
 * 串口纪律四条（契约 §组件库 / AC-16；语义冻结、措辞可润色；纪律②按名点名
 * ConfirmForm 并引用 A3 风险表：重启/擦除/恢复出厂=high，写参数/存储=medium，查询=low）。
 */
const serialRules = [
  "先 serial_list_ports 列出端口，再 serial_configure/serial_open；未在列表中的端口不得操作。",
  '高风险命令（重启/擦除/恢复出厂类，如 AT+RESET，serial_send 返回 risk="high"）必须先出 ConfirmForm（risk="high"）获得用户确认，再 serial_send。',
  "界面数据只能来自工具返回值，不得编造端口、参数或读数。",
  '工具返回 {blocked:"manual-mode"} 时，告知用户用固定壳的模式开关切回 agent 模式后重试，不得反复重试写操作。',
];

/**
 * 独立无组件文件（server 可安全 import）：bindings 与 examples 继承内建，
 * additionalRules 在内建规则后追加串口纪律四条。library.ts 将其并入 spec。
 */
export const promptOptions: PromptOptions = {
  ...base,
  additionalRules: [...(base.additionalRules ?? []), ...serialRules],
};
