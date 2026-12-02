"use client";

import React, { useMemo, useState } from "react";
import type { CurvePoint } from "@/types/dashboard";

interface EquityChartProps {
  primaryCurve: CurvePoint[];
  primaryLabel: string;
  secondaryCurve: CurvePoint[];
  secondaryLabel: string;
  mode?: "equity" | "drawdown";
}

export default function EquityChart({
  primaryCurve,
  primaryLabel,
  secondaryCurve,
  secondaryLabel,
  mode = "equity",
}: EquityChartProps) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const aligned = useMemo(() => {
    const secMap = new Map(secondaryCurve.map((p) => [p.date, p]));
    return primaryCurve.map((p, idx) => {
      const s = secMap.get(p.date) || secondaryCurve[Math.min(idx, secondaryCurve.length - 1)];
      return {
        date: p.date,
        pVal: mode === "equity" ? p.equity : p.drawdown,
        sVal: s ? (mode === "equity" ? s.equity : s.drawdown) : mode === "equity" ? 100 : 0,
      };
    });
  }, [primaryCurve, secondaryCurve, mode]);

  if (aligned.length < 2) {
    return <div className="h-52 flex items-center justify-center text-slate-500 text-sm">載入圖表數據中...</div>;
  }

  const width = 680;
  const height = 240;
  const padL = 48;
  const padR = 14;
  const padT = 16;
  const padB = 28;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const allVals = aligned.flatMap((d) => [d.pVal, d.sVal]);
  const minVal = mode === "drawdown" ? Math.min(...allVals, -5) * 1.08 : Math.min(...allVals, 80) * 0.95;
  const maxVal = mode === "drawdown" ? 0 : Math.max(...allVals, 120) * 1.04;
  const span = Math.max(maxVal - minVal, 1);

  const toX = (i: number) => padL + (i / (aligned.length - 1)) * plotW;
  const toY = (v: number) => padT + plotH - ((v - minVal) / span) * plotH;

  const primaryPath = aligned
    .map((d, i) => `${i === 0 ? "M" : "L"}${toX(i).toFixed(1)},${toY(d.pVal).toFixed(1)}`)
    .join(" ");
  const secondaryPath = aligned
    .map((d, i) => `${i === 0 ? "M" : "L"}${toX(i).toFixed(1)},${toY(d.sVal).toFixed(1)}`)
    .join(" ");

  const areaPath = `${primaryPath} L${toX(aligned.length - 1).toFixed(1)},${(padT + plotH).toFixed(
    1
  )} L${padL},${(padT + plotH).toFixed(1)} Z`;

  const activeIdx = hoverIdx !== null ? hoverIdx : aligned.length - 1;
  const activePoint = aligned[activeIdx];

  const yTicks = [0, 0.25, 0.5, 0.75, 1].map((t) => minVal + t * span);

  const handlePointer = (clientX: number, rect: DOMRect) => {
    const relX = ((clientX - rect.left) / rect.width) * width;
    const ratio = Math.max(0, Math.min(1, (relX - padL) / plotW));
    setHoverIdx(Math.round(ratio * (aligned.length - 1)));
  };

  return (
    <div className="w-full select-none">
      {/* Live readout header */}
      <div className="flex flex-wrap items-center justify-between gap-2 mb-2 text-xs">
        <span className="text-slate-400 font-mono">{activePoint.date}</span>
        <div className="flex items-center gap-3">
          <span className="flex items-center gap-1.5 font-semibold text-amber-400">
            <span className="w-2.5 h-2.5 rounded-full bg-amber-400 inline-block" />
            {primaryLabel}:{" "}
            {mode === "equity"
              ? `${activePoint.pVal.toFixed(0)} (${activePoint.pVal >= 100 ? "+" : ""}${(
                  activePoint.pVal - 100
                ).toFixed(1)}%)`
              : `${activePoint.pVal.toFixed(1)}%`}
          </span>
          <span className="flex items-center gap-1.5 text-sky-400">
            <span className="w-2.5 h-2.5 rounded-full bg-sky-400 inline-block" />
            {secondaryLabel}:{" "}
            {mode === "equity"
              ? `${activePoint.sVal.toFixed(0)} (${activePoint.sVal >= 100 ? "+" : ""}${(
                  activePoint.sVal - 100
                ).toFixed(1)}%)`
              : `${activePoint.sVal.toFixed(1)}%`}
          </span>
        </div>
      </div>

      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="w-full h-auto touch-pan-y cursor-crosshair overflow-visible"
        onMouseMove={(e) => handlePointer(e.clientX, e.currentTarget.getBoundingClientRect())}
        onMouseLeave={() => setHoverIdx(null)}
        onTouchMove={(e) => {
          if (e.touches[0]) {
            handlePointer(e.touches[0].clientX, e.currentTarget.getBoundingClientRect());
          }
        }}
      >
        <defs>
          <linearGradient id="amberGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#f59e0b" stopOpacity="0.32" />
            <stop offset="100%" stopColor="#f59e0b" stopOpacity="0.0" />
          </linearGradient>
        </defs>

        {/* Horizontal gridlines */}
        {yTicks.map((tv, idx) => {
          const y = toY(tv);
          return (
            <g key={idx}>
              <line
                x1={padL}
                x2={width - padR}
                y1={y}
                y2={y}
                stroke="#1e293b"
                strokeDasharray="3 3"
                strokeWidth="1"
              />
              <text
                x={padL - 6}
                y={y + 3}
                textAnchor="end"
                className="fill-slate-500 text-[10px] font-mono"
              >
                {mode === "equity" ? `${Math.round(tv)}` : `${Math.round(tv)}%`}
              </text>
            </g>
          );
        })}

        {/* Area & curves */}
        {mode === "equity" && <path d={areaPath} fill="url(#amberGrad)" />}
        <path
          d={secondaryPath}
          fill="none"
          stroke="#38bdf8"
          strokeWidth="1.8"
          strokeDasharray="4 3"
        />
        <path
          d={primaryPath}
          fill="none"
          stroke={mode === "equity" ? "#fbbf24" : "#fb7185"}
          strokeWidth="2.4"
        />

        {/* Active crosshair */}
        <line
          x1={toX(activeIdx)}
          x2={toX(activeIdx)}
          y1={padT}
          y2={padT + plotH}
          stroke="#94a3b8"
          strokeWidth="1"
          strokeDasharray="2 2"
        />
        <circle
          cx={toX(activeIdx)}
          cy={toY(activePoint.sVal)}
          r="3.5"
          fill="#38bdf8"
        />
        <circle
          cx={toX(activeIdx)}
          cy={toY(activePoint.pVal)}
          r="4.5"
          fill={mode === "equity" ? "#fbbf24" : "#fb7185"}
          stroke="#080c14"
          strokeWidth="1.5"
        />

        {/* X-axis year ticks */}
        {[0, 0.25, 0.5, 0.75, 1].map((r, i) => {
          const idx = Math.round(r * (aligned.length - 1));
          return (
            <text
              key={i}
              x={toX(idx)}
              y={height - 6}
              textAnchor={i === 0 ? "start" : i === 4 ? "end" : "middle"}
              className="fill-slate-500 text-[10px] font-mono"
            >
              {aligned[idx].date.slice(0, 7)}
            </text>
          );
        })}
      </svg>
    </div>
  );
}
