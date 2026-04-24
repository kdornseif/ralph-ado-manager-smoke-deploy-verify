import type { ChangeSetStatus } from "../types";

const badgeColors: Record<ChangeSetStatus, { bg: string; color: string }> = {
  draft:    { bg: "#e8e8e8", color: "#333" },
  proposed: { bg: "#ddeeff", color: "#005a9e" },
  approved: { bg: "#dff6dd", color: "#107c10" },
  applied:  { bg: "#c3f0c8", color: "#0b5a0b" },
  rejected: { bg: "#fde7e9", color: "#6e0e0e" },
  promoted: { bg: "#ede0ff", color: "#5c00a3" },
};

interface StatusBadgeProps {
  status: ChangeSetStatus;
}

export default function StatusBadge({ status }: StatusBadgeProps) {
  const { bg, color } = badgeColors[status] ?? { bg: "#e8e8e8", color: "#333" };
  return (
    <span
      style={{
        padding: "2px 8px",
        borderRadius: 12,
        fontSize: "0.8rem",
        fontWeight: 600,
        background: bg,
        color,
        display: "inline-block",
        whiteSpace: "nowrap",
      }}
    >
      {status}
    </span>
  );
}
