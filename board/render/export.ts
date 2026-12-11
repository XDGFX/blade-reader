// Exports the built board for render.py: a GLB whose board texture marks each layer in its own
// flat colour, so Blender can give mask, tin, masked copper and silk their own materials, and a
// list of the parts that have no 3D model, for Blender to draw.
// Run in board/ after a build: bun render/export.ts

import { mkdirSync, readFileSync, writeFileSync } from "node:fs"
import { convertCircuitJsonToGltf } from "circuit-json-to-gltf"
import { pcb, WAYS_A } from "../index.circuit"

const OUT = "render/out"
const circuit = JSON.parse(readFileSync("dist/index/circuit.json", "utf8")) as any[]
mkdirSync(OUT, { recursive: true })

// Each layer's ID colour; render.py reads them back channel by channel.
const glb = await convertCircuitJsonToGltf(circuit, {
  format: "glb",
  boardTextureResolution: 8192,
  backgroundColor: "#000000", // mask over bare laminate
  solderMaskWithCopperColor: "#0000ff", // copper under mask
  copperColor: "#ff0000", // exposed copper: HASL tin
  silkscreenColor: "#00ff00",
})
writeFileSync(`${OUT}/board.glb`, Buffer.from(glb as ArrayBuffer))

const of = (type: string) => circuit.filter((e) => e.type === type)
const source = new Map(of("source_component").map((s) => [s.source_component_id, s]))
const pads = of("pcb_smtpad")

// Parts with neither a model nor a footprinter string, which the GLB leaves out. The way-screw
// lands have no pads and stay bare.
const parts = of("cad_component")
  .filter((c) => !c.model_obj_url && !c.footprinter_string)
  .map((c) => {
    const own = pads.filter((p) => p.pcb_component_id === c.pcb_component_id)
    if (own.length === 0) return undefined
    const xs = own.flatMap((p) => [p.x - p.width / 2, p.x + p.width / 2])
    const ys = own.flatMap((p) => [p.y - p.height / 2, p.y + p.height / 2])
    return {
      name: source.get(c.source_component_id)?.name,
      kind: source.get(c.source_component_id)?.ftype,
      pads: own.map((p) => ({ x: p.x, y: p.y, w: p.width, h: p.height })),
      box: { x0: Math.min(...xs), x1: Math.max(...xs), y0: Math.min(...ys), y1: Math.max(...ys) },
    }
  })
  .filter(Boolean)

// Two modelled parts, to fit circuit coordinates to the GLB's.
const anchors = of("cad_component")
  .filter((c) => c.model_obj_url)
  .slice(0, 2)
  .map((c) => ({ name: source.get(c.source_component_id)?.name, ...c.position }))

// The fuse panel's positive end on its centreline, for render.py to stand the panel on.
const panelOrigin = pcb(0, 0)

// The output nuts and the ground nut, where render.py lands the wires.
const nuts = of("pcb_component")
  .map((p) => ({ name: source.get(p.source_component_id)?.name as string, x: p.center.x, y: p.center.y }))
  .filter((n) => /^N\d+$/.test(n.name))

writeFileSync(`${OUT}/parts.json`, JSON.stringify({ parts, anchors, panelOrigin, waysA: WAYS_A, nuts }, null, 1))
console.log(`board.glb and ${parts.length} drawn parts in ${OUT}/`)
