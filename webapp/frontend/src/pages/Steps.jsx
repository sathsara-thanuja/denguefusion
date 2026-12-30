import React from "react";
import { useT } from "../i18n.js";

export default function Steps({ steps, step, english }) {
  const { t } = useT();
  return (
    <div className="steps">
      {steps.map((s, i) => (
        <div key={s} className={"step" + (i <= step ? " done" : "")}>
          <div className="dot">{i < step ? "✓" : i + 1}</div>{english ? s : t.steps[s] || s}
        </div>
      ))}
    </div>
  );
}
