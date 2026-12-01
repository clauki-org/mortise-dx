// SPDX-FileCopyrightText: 2026 Mortise DX contributors
// SPDX-License-Identifier: Apache-2.0
//
// Sơ đồ chỉ xem của trình thiết kế quy trình (ADR 0102), vẽ bằng React Flow (`@xyflow/react`, MIT) từ danh sách bước
// qua processDiagram.ts. Không kéo, nối hay sửa trên sơ đồ: mọi thay đổi làm ở danh sách, nên sơ đồ luôn khớp với BPMN
// máy chủ sẽ sinh. Danh sách bước là bản đọc được bằng bàn phím và trình đọc màn hình; sơ đồ là hình minh họa.

import { Box } from "@mantine/core";
import { Background, Controls, type Edge, MarkerType, type Node, ReactFlow } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useMemo } from "react";
import type { ProcessDesign } from "./processDesign";
import { type DiagramKind, diagramOf } from "./processDiagram";

const STYLE: Record<DiagramKind, React.CSSProperties> = {
  start: { borderRadius: 999, width: 120 },
  end: { borderRadius: 999, width: 160 },
  task: { borderRadius: 8, width: 240, fontWeight: 600 },
  wait: { borderRadius: 8, width: 240, borderStyle: "dashed" },
  gateway: { borderRadius: 4, width: 200, transform: "skewX(-8deg)" },
};

export function ProcessDiagram({ design }: { design: ProcessDesign }) {
  const { nodes, edges } = useMemo(() => {
    const flow = diagramOf(design);
    const nodes: Node[] = flow.nodes.map((node) => ({
      id: node.id,
      position: { x: node.x, y: node.y },
      data: { label: node.label },
      style: { ...STYLE[node.kind], fontSize: 12 },
      draggable: false,
      connectable: false,
      selectable: false,
    }));
    const edges: Edge[] = flow.edges.map((edge) => ({
      ...edge,
      markerEnd: { type: MarkerType.ArrowClosed },
      selectable: false,
    }));
    return { nodes, edges };
  }, [design]);
  return (
    <Box
      h={460}
      style={{ border: "1px solid var(--mantine-color-default-border)", borderRadius: 8 }}
      component="section"
      aria-label={`Sơ đồ quy trình ${design.name}, vẽ từ danh sách bước`}
    >
      <ReactFlow
        nodes={nodes}
        edges={edges}
        fitView
        nodesDraggable={false}
        nodesConnectable={false}
        elementsSelectable={false}
        zoomOnScroll={false}
        preventScrolling={false}
      >
        <Background />
        <Controls showInteractive={false} />
      </ReactFlow>
    </Box>
  );
}
