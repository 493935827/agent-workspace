"use client";

import { useCallback, useEffect, useState } from "react";

import {
  LEGAL_BAUDS,
  fetchSerialPorts,
  type PortInfo,
  type WorkbenchStatus,
} from "./serial-contract";

interface ConnectionPanelProps {
  /** GET /api/workbench/status 的对账结果（打开态/当前配置）。 */
  status: WorkbenchStatus | null;
  /** 有写操作在途（open/close/configure/mode），期间禁用全部动作按钮。 */
  busy: boolean;
  /** 每次写操作完成后由根组件自增，触发端口列表重新拉取。 */
  refreshTick: number;
  onOpenPort: (port: string) => void;
  onClosePort: () => void;
  onConfigure: (port: string, baud: number) => void;
}

function configSummary(status: WorkbenchStatus | null): string {
  const config = status?.config;
  if (!config) return "默认 115200 8N1";
  const parityFlag =
    config.parity === "none" ? "N" : config.parity === "even" ? "E" : "O";
  return `${config.baud} ${config.data_bits}${parityFlag}${config.stop_bits}`;
}

function describe(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

/**
 * 连接面板：GET /api/serial/ports 拉列表（AC-10；挂载与每次写后 tick 自增
 * 都会重取）；打开/关闭/配置动作经 POST /api/serial/[action]（AC-11）。
 * 写后由根组件 GET /api/workbench/status 对账（不乐观锁，contract §固定壳）。
 * 引擎返回 {blocked:"manual-mode"} 时由根组件展示提示。
 */
export function ConnectionPanel({
  status,
  busy,
  refreshTick,
  onOpenPort,
  onClosePort,
  onConfigure,
}: ConnectionPanelProps) {
  const [ports, setPorts] = useState<PortInfo[] | null>(null);
  const [portsError, setPortsError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [uiSelected, setUiSelected] = useState<string | null>(null);
  const [uiBaud, setUiBaud] = useState<number | null>(null);
  const [localTick, setLocalTick] = useState(0);

  // 端口列表加载：挂载（tick=0）、写后对账（根组件 tick）与手动刷新
  // （localTick）共用一条管线；setState 全部在回调里，竞态用 cancelled 拦截。
  useEffect(() => {
    let cancelled = false;
    fetchSerialPorts().then(
      (res) => {
        if (cancelled) return;
        setPorts(res.ports);
        setPortsError(null);
      },
      (err) => {
        if (cancelled) return;
        setPortsError(describe(err));
      },
    ).finally(() => {
      if (!cancelled) setLoading(false);
    });
    return () => {
      cancelled = true;
    };
  }, [refreshTick, localTick]);

  const refresh = useCallback(() => {
    setLocalTick((n) => n + 1);
  }, []);

  // 选中口：本地点击优先，回退引擎的 selected/首个端口（渲染期派生，无 effect 同步）。
  const selectedPort =
    uiSelected && ports?.some((p) => p.port === uiSelected)
      ? uiSelected
      : (ports?.find((p) => p.selected)?.port ?? ports?.[0]?.port ?? null);
  const selectedInfo = ports?.find((p) => p.port === selectedPort) ?? null;
  const baudValue =
    uiBaud ?? selectedInfo?.baud ?? status?.config?.baud ?? 115200;
  const baudOptions = Array.from(new Set<number>([...LEGAL_BAUDS, baudValue])).sort(
    (a, b) => a - b,
  );

  return (
    <section className="wb-panel" aria-label="串口连接面板">
      <header className="wb-panel__head">
        <span className="wb-panel__title">连接面板</span>
        <button
          type="button"
          className="wb-btn wb-btn--small"
          onClick={refresh}
          disabled={loading}
        >
          刷新
        </button>
      </header>

      {ports === null && !portsError && (
        <p className="wb-panel__hint">{loading ? "正在拉取端口列表…" : "尚无端口数据。"}</p>
      )}
      {portsError && <p className="wb-panel__error">端口列表拉取失败：{portsError}</p>}
      {ports !== null && ports.length === 0 && (
        <p className="wb-panel__hint">引擎未返回任何端口。</p>
      )}

      {ports !== null && ports.length > 0 && (
        <ul className="wb-ports">
          {ports.map((info) => {
            const selected = info.port === selectedPort;
            return (
              <li key={info.port}>
                <button
                  type="button"
                  className={`wb-port${selected ? " wb-port--selected" : ""}`}
                  aria-pressed={selected}
                  onClick={() => setUiSelected(info.port)}
                >
                  <span
                    aria-hidden
                    className={`wb-port__state wb-port__state--${info.state}`}
                  >
                    {info.state === "open" ? "●" : "○"}
                  </span>
                  <span className="wb-port__id">
                    <span className="wb-port__name">
                      {info.port}
                      {info.device_attached ? "" : "（未接设备）"}
                    </span>
                    <span className="wb-port__label">{info.label}</span>
                  </span>
                  <span className="wb-port__baud">
                    {info.baud !== null ? `${info.baud} bps` : ""}
                  </span>
                </button>
              </li>
            );
          })}
        </ul>
      )}

      <div className="wb-config">
        <label className="wb-config__field">
          <span>波特率</span>
          <select
            value={baudValue}
            onChange={(event) => setUiBaud(Number(event.target.value))}
            disabled={busy}
          >
            {baudOptions.map((baud) => (
              <option key={baud} value={baud}>
                {baud}
              </option>
            ))}
          </select>
        </label>
        <span className="wb-config__current">当前：{configSummary(status)}</span>
      </div>

      <div className="wb-actions">
        <button
          type="button"
          className="wb-btn wb-btn--primary"
          disabled={busy || selectedPort === null}
          onClick={() => {
            if (selectedPort) onOpenPort(selectedPort);
          }}
        >
          打开
        </button>
        <button
          type="button"
          className="wb-btn"
          disabled={busy || !status?.open}
          onClick={onClosePort}
        >
          关闭
        </button>
        <button
          type="button"
          className="wb-btn"
          disabled={busy || selectedPort === null}
          onClick={() => {
            if (selectedPort) onConfigure(selectedPort, baudValue);
          }}
        >
          应用配置
        </button>
      </div>
    </section>
  );
}
