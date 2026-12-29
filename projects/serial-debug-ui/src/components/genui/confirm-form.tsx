"use client";

import { Button, Input, Label, Tag } from "@openuidev/react-components";
import {
  defineComponent,
  FormNameContext,
  FormValidationContext,
  useCreateFormValidation,
  useIsStreaming,
  useSetFieldValue,
  useTriggerAction,
} from "@openuidev/react-lang";
import { useId, useState } from "react";
import { z } from "zod/v4";

const mono =
  'var(--openui-intelligent-mono, ui-monospace, SFMono-Regular, Menlo, Consolas, monospace)';
const muted =
  'var(--openui-intelligent-muted, var(--openui-text-neutral-secondary, oklch(0.097 0 0 / 0.6)))';
const border =
  'var(--openui-intelligent-border, color-mix(in srgb, var(--openui-intelligent-ink, var(--openui-text-neutral-primary, oklch(0.097 0 0))) 8%, transparent))';
const radius =
  'var(--openui-intelligent-radius-md, 10px)';

const ConfirmFormSchema = z.object({
  command: z.string(),
  risk: z.enum(["low", "medium", "high"]),
  reason: z.string(),
  confirmLabel: z.string().optional(),
});

const riskMeta = {
  low: { variant: "info", text: "低风险", destructive: false },
  medium: { variant: "warning", text: "中风险", destructive: false },
  high: { variant: "danger", text: "高风险", destructive: true },
} as const;

/**
 * 风险命令确认表单（契约 §组件）：内嵌 Form+Input+Button，确认经 @ToAssistant 回传，
 * 固定话术「确认发送：{command}」/「取消发送：{command}」。位置式 props：
 * command、risk、reason 必填在前，confirmLabel 可选在后（默认 "确认发送"）。
 */
export const ConfirmForm = defineComponent({
  name: "ConfirmForm",
  description:
    '风险命令确认表单：向用户确认后再发送串口命令。command 是待确认的完整命令原文（如 "AT+RESET"）；risk 是风险级（"low" 查询类 / "medium" 写参数类 / "high" 重启、擦除、恢复出厂类，risk="high" 的命令必须先用此组件）；reason 是需要确认的一句话原因；confirmLabel 是确认按钮文字（默认 "确认发送"）。用户点击确认后组件自动以固定话术回传助手，不要再自己用 @ToAssistant 转发命令；普通查询或展示不需要确认的命令不要用它。',
  props: ConfirmFormSchema,
  component: function ConfirmFormView({ props, statementId }) {
    const id = useId();
    const inputId = useId();
    const validation = useCreateFormValidation();
    const formName = statementId ?? id;
    const trigger = useTriggerAction();
    const setFieldValue = useSetFieldValue();
    const streaming = useIsStreaming();
    const [note, setNote] = useState("");
    const meta = riskMeta[props.risk];
    const confirmText = props.confirmLabel ?? "确认发送";
    return (
      <FormValidationContext.Provider value={validation}>
        <FormNameContext.Provider value={formName}>
          <div
            style={{
              display: "flex",
              flexDirection: "column",
              gap: 12,
              padding: 16,
              border: `1px solid ${border}`,
              borderRadius: radius,
              minWidth: 0,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
              <Tag text={meta.text} size="sm" variant={meta.variant} />
              <span
                style={{
                  fontFamily: mono,
                  fontSize: 13,
                  fontWeight: 600,
                  wordBreak: "break-all",
                }}
              >
                {props.command}
              </span>
            </div>
            <div style={{ fontSize: 13, color: muted }}>{props.reason}</div>
            <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <Label htmlFor={inputId}>备注（可选，随确认回传）</Label>
              <Input
                id={inputId}
                size="large"
                value={note}
                placeholder="如：已确认设备可安全重启"
                disabled={streaming}
                onChange={(event) => {
                  const text = event.target.value;
                  setNote(text);
                  setFieldValue(formName, "Input", "note", text, true);
                }}
              />
            </div>
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
              <Button
                variant="primary"
                tone={meta.destructive ? "destructive" : "default"}
                size="small"
                disabled={streaming}
                onClick={() => trigger(`确认发送：${props.command}`, formName)}
              >
                {confirmText}
              </Button>
              <Button
                variant="secondary"
                size="small"
                disabled={streaming}
                onClick={() => trigger(`取消发送：${props.command}`, formName)}
              >
                取消
              </Button>
            </div>
          </div>
        </FormNameContext.Provider>
      </FormValidationContext.Provider>
    );
  },
});
