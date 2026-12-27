import { useEffect, useRef } from "react";
import type { Projection, ProjLabel } from "../../api/analytics";

// Ordre de dessin recommandé par P2 : légitimes d'abord, puis incertains, puis fraudes (les cas rares restent visibles).
const CLASSES: { label: ProjLabel; name: string; color: string }[] = [
  { label: "legitimate", name: "Legitimate (approved)", color: "#24c995" },
  { label: "uncertain", name: "Uncertain (sent to review)", color: "#ffb45f" },
  { label: "fraud", name: "Fraud (blocked)", color: "#ff647c" },
];

/**
 * Projection 2D (scattergl) ou 3D (scatter3d) en WebGL : zoom, rotation, survol (tx_id, label, p, u, vraie classe),
 * légende cliquable. Le moteur Plotly est téléchargé à la demande (2D et 3D = deux fichiers distincts).
 * À remonter avec une clé différente (key) quand la méthode ou la dimension change.
 */
export default function UmapPlot({ data }: { data: Projection }) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    let cancelled = false;
    let purge: (() => void) | undefined;
    const is3d = data.dimensions === 3;

    (async () => {
      const Plotly = (is3d ? await import("plotly.js-gl3d-dist-min") : await import("plotly.js-gl2d-dist-min")).default;
      if (cancelled) return;

      const traces = CLASSES.map((c) => {
        const pts = data.points.filter((p) => p.label === c.label);
        const text = pts.map((p) => {
          const truth = p.true_class === undefined ? "" : `<br>true class (demo): ${p.true_class}`;
          const pu = p.p === undefined ? "" : `<br>p = ${p.p.toFixed(4)} · u = ${(p.u ?? 0).toFixed(2)}`;
          return `${p.tx_id}<br>${c.label}${pu}${truth}`;
        });
        const base = { mode: "markers", name: `${c.name} (${pts.length})`, text, hovertemplate: "%{text}<extra></extra>" };
        return is3d
          ? { ...base, type: "scatter3d", x: pts.map((p) => p.x), y: pts.map((p) => p.y), z: pts.map((p) => p.z), marker: { size: 2.5, opacity: 0.8, color: c.color } }
          : { ...base, type: "scattergl", x: pts.map((p) => p.x), y: pts.map((p) => p.y), marker: { size: 4, opacity: 0.7, color: c.color } };
      });

      const hidden = { showgrid: false, zeroline: false, showticklabels: false };
      const layout = {
        paper_bgcolor: "rgba(0,0,0,0)", plot_bgcolor: "#0d1627",
        font: { color: "#aab4c8", size: 11 },
        margin: { l: 10, r: 10, t: 10, b: 10 },
        legend: { orientation: "h", y: -0.02 },
        hovermode: "closest",
        ...(is3d
          ? { scene: { bgcolor: "#0d1627", xaxis: { ...hidden, visible: false }, yaxis: { ...hidden, visible: false }, zaxis: { ...hidden, visible: false } } }
          : { xaxis: hidden, yaxis: hidden, dragmode: "zoom" }),
      };

      await Plotly.react(el, traces, layout, { responsive: true, displaylogo: false, scrollZoom: !is3d });
      purge = () => Plotly.purge(el);
    })();

    return () => {
      cancelled = true;
      purge?.();
    };
  }, [data]);

  return <div ref={ref} className="umap-plot" />;
}
