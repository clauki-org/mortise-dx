// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Dựng nút và cạnh của sơ đồ chỉ xem từ danh sách bước (ADR 0102), theo đúng đường đi workflow-api sinh ra trong BPMN
// (design_bpmn.py): bước nối tiếp từ trên xuống, bước có nút quyết định rẽ sang điểm "Trả lại", nhánh rẽ chạy các bước
// của nó khi điều kiện đúng, không thì đi thẳng tới bước sau nhánh. Hàm thuần để kiểm thử không cần vẽ React Flow.

import { conditionText, durationText, type ProcessDesign, type Step } from "./processDesign";

export type DiagramKind = "start" | "task" | "wait" | "gateway" | "end";
export type DiagramNode = { id: string; kind: DiagramKind; label: string; x: number; y: number };
export type DiagramEdge = { id: string; source: string; target: string; label?: string };

const ROW = 90;
const SIDE = 280;
const START = "start-event";

type Source = { id: string; label?: string };

class Layout {
  nodes: DiagramNode[] = [];
  edges: DiagramEdge[] = [];
  row = 0;

  add(id: string, kind: DiagramKind, label: string, x = 0): void {
    this.nodes.push({ id, kind, label, x, y: this.row * ROW });
    if (x === 0) this.row += 1;
  }

  link(sources: Source[], target: string): void {
    for (const source of sources) {
      this.edges.push({ id: `${source.id}->${target}`, source: source.id, target, label: source.label });
    }
  }

  step(step: Step, sources: Source[]): Source[] {
    if (step.kind === "wait") {
      this.add(step.id, "wait", `${step.name} (${durationText(step.duration)})`);
      this.link(sources, step.id);
      return [{ id: step.id }];
    }
    if (step.kind === "branch") {
      this.add(step.id, "gateway", `Nếu ${conditionText(step)}`);
      this.link(sources, step.id);
      let inner: Source[] = [{ id: step.id, label: "đúng" }];
      for (const nested of step.steps) inner = this.step(nested, inner);
      return [...inner, { id: step.id, label: "không" }];
    }
    const who = step.authority ? "theo bảng phân cấp" : (step.role ?? "");
    this.add(step.id, "task", `${step.name} (${who}${step.four_eyes ? ", người lập không tự duyệt" : ""})`);
    this.link(sources, step.id);
    if (!step.decision) return [{ id: step.id }];
    const gateway = `decide-${step.id}`;
    const row = this.row;
    this.add(gateway, "gateway", "Duyệt?");
    this.nodes.push({ id: step.decision.end_id, kind: "end", label: step.decision.end_name, x: SIDE, y: row * ROW });
    this.link([{ id: step.id }], gateway);
    this.link([{ id: gateway, label: "Trả lại" }], step.decision.end_id);
    return [{ id: gateway, label: "Duyệt" }];
  }
}

export function diagramOf(design: ProcessDesign): { nodes: DiagramNode[]; edges: DiagramEdge[] } {
  const layout = new Layout();
  layout.add(START, "start", "Bắt đầu");
  let sources: Source[] = [{ id: START }];
  for (const step of design.steps) sources = layout.step(step, sources);
  layout.add(design.end_id, "end", design.end_name);
  layout.link(sources, design.end_id);
  return { nodes: layout.nodes, edges: layout.edges };
}
