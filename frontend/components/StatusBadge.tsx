import type { JobStatus, RecipeStatus } from "@/lib/types";

const recipeTones: Record<string, string> = {
  aprobada: "border-sage/40 bg-sage/10 text-sage",
  por_revisar: "border-accent/45 bg-accent/10 text-accent",
  descartada: "border-ink-soft/30 bg-ink-soft/10 text-ink-soft",
};

const jobTones: Record<string, string> = {
  en_cola: "border-accent/50 bg-accent/10 text-accent",
  procesando: "border-accent/60 bg-accent/15 text-accent",
  lista: "border-sage/40 bg-sage/10 text-sage",
  fallida: "border-danger/40 bg-danger/10 text-danger",
  cancelada: "border-ink-soft/30 bg-ink-soft/10 text-ink-soft",
};

const jobLabels: Record<string, string> = {
  en_cola: "En cola",
  procesando: "Procesando",
  lista: "Lista",
  fallida: "Fallida",
  cancelada: "Cancelada",
};

const recipeLabels: Record<string, string> = {
  aprobada: "Aprobada",
  por_revisar: "Por revisar",
  descartada: "Descartada",
};

export function StatusBadge({
  status,
}: {
  status: RecipeStatus | JobStatus;
}) {
  const tones = status in jobLabels ? jobTones : recipeTones;
  const labels = status in jobLabels ? jobLabels : recipeLabels;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[0.68rem] font-semibold uppercase tracking-[0.12em] ${tones[status] ?? ""}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" aria-hidden />
      {labels[status] ?? status}
    </span>
  );
}
