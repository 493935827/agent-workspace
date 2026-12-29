/** Entry point for `openui generate src/lib/library.ts --spec`, which writes both exports to `src/generated/spec.json`. */
import { library as baseLibrary } from "@openuidev/intelligent-ui-library";
import { CaptureReport } from "../components/genui/capture-report";
import { ConfirmForm } from "../components/genui/confirm-form";
import { LogExcerpt } from "../components/genui/log-excerpt";
import { PortStatus } from "../components/genui/port-status";

/**
 * 内置库（intelligent-ui-library@0.0.6，root=Col）+ 4 个串口自定义组件（契约 §组件）。
 * extend 在模块顶层执行一次：产新库、基座不动；parser 按库身份缓存，勿在渲染期重建。
 * 注：基座容器（Col/Row/Card/Box）children 为 z.array(z.any())，无类型化 content slot，
 * extend 的 slots 机制对其报错（"has no content slot"）；故以无 slots 方式 add——
 * 容器 children 不设类型限制，四件组件在 Col/Card/Row/Box 内均可直接组合（契约意图）。
 */
export const library = baseLibrary.extend({
  components: {
    add: [PortStatus, LogExcerpt, ConfirmForm, CaptureReport],
  },
});

export { promptOptions } from "./prompt-options";
