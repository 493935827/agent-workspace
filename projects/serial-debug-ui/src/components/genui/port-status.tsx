"use client";

import { Tag } from "@openuidev/react-components";
import { defineComponent } from "@openuidev/react-lang";
import { z } from "zod/v4";

const mono =
  'var(--openui-intelligent-mono, ui-monospace, SFMono-Regular, Menlo, Consolas, monospace)';
const muted =
  'var(--openui-intelligent-muted, var(--openui-text-neutral-secondary, oklch(0.097 0 0 / 0.6)))';

const PortStatusSchema = z.object({
  port: z.string(),
  state: z.enum(["closed", "open"]),
  baud: z.number().optional(),
  label: z.string().optional(),
});

/**
 * 串口端口状态条（契约 §组件）。
 * 参数位置式：必填在前（port、state），可选在后（baud、label）。
 */
export const PortStatus = defineComponent({
  name: "PortStatus",
  description:
    '端口状态条：一行展示某个串口当前的连接状态。port 是端口名（如 "COM3"，取自 serial_list_ports 返回）；state 是连接状态（"open" 已打开 / "closed" 未打开）；baud 是波特率，单位 bps（已打开且已配置时提供）；label 是设备短标签（如 "SNS-01 传感器节点"）。展示端口连接状态时用它，不要用 Badge 手工拼状态条。',
  props: PortStatusSchema,
  component: ({ props }) => {
    const open = props.state === "open";
    return (
      <span
        style={{
          display: "inline-flex",
          alignItems: "center",
          gap: 8,
          flexWrap: "wrap",
          fontSize: 13,
          minWidth: 0,
        }}
      >
        <Tag text={open ? "已打开" : "未打开"} size="sm" variant={open ? "success" : "danger"} />
        <span style={{ fontFamily: mono, fontVariantNumeric: "tabular-nums", fontWeight: 600 }}>
          {props.port}
        </span>
        {props.baud != null && (
          <span style={{ fontFamily: mono, fontVariantNumeric: "tabular-nums", color: muted }}>
            {props.baud} bps
          </span>
        )}
        {props.label && <span style={{ color: muted }}>{props.label}</span>}
      </span>
    );
  },
});
