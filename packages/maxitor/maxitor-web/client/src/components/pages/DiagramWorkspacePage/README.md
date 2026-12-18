# DiagramWorkspacePage


<p align="center">
  <a href="https://github.com/bystrovmaxim/gnomon"><img src="https://img.shields.io/badge/license-Apache_2.0-blue" alt="Apache-2.0"></a>
  <a href="https://react.dev/"><img src="https://img.shields.io/badge/React-19-61dafb?logo=react&logoColor=white" alt="React 19"></a>
  <a href="https://www.typescriptlang.org/"><img src="https://img.shields.io/badge/TypeScript-5.7-3178c6?logo=typescript&logoColor=white" alt="TypeScript"></a>
  <a href="../../../../README.md"><img src="https://img.shields.io/badge/docs-Maxitor%20client-blue" alt="Maxitor client"></a>
</p>

Maxitor creates a [`Diagram`](../../../../../../../gnomon-graph-viewer/src/shared/Diagram.tsx) for each visible pane and supplies its selected scope, ordered revisions, refresh generation and [reader](../../../api/diagramReader.ts). The viewer owns routing, page settings, room state and saved links. See [how to add a diagram family](../../../../../../../gnomon-graph-viewer/docs/adding-a-diagram.md).

## Files

| File | Responsibility |
|------|----------------|
| `DiagramWorkspacePage.tsx` | Bind the selected drawing or show the empty workspace. |
