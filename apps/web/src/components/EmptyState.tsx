"use client";

import React from "react";

type IllustrationKind = "watering-can" | "field" | "sprout";

interface EmptyStateProps {
  illustration: IllustrationKind;
  title: string;
  description: string;
  action?: React.ReactNode;
}

function Illustration({ kind }: { kind: IllustrationKind }) {
  if (kind === "watering-can") {
    return (
      <svg
        width="88"
        height="88"
        viewBox="0 0 88 88"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
      >
        <path
          d="M28 40H58V66C58 68.2 56.2 70 54 70H32C29.8 70 28 68.2 28 66V40Z"
          stroke="#5C4033"
          strokeWidth="2.5"
          fill="#D4A574"
          fillOpacity="0.25"
        />
        <path
          d="M34 40V30C34 25.6 37.6 22 42 22H46C50.4 22 54 25.6 54 30V40"
          stroke="#5C4033"
          strokeWidth="2.5"
          strokeLinecap="round"
        />
        <path
          d="M58 50L74 36M74 36L78 40M74 36L70 32"
          stroke="#5C4033"
          strokeWidth="2.5"
          strokeLinecap="round"
        />
        <circle cx="76" cy="48" r="2" fill="#6B7F3A" />
        <circle cx="72" cy="54" r="2" fill="#6B7F3A" />
      </svg>
    );
  }

  if (kind === "field") {
    return (
      <svg
        width="88"
        height="88"
        viewBox="0 0 88 88"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
      >
        <path
          d="M14 62L30 34H58L74 62H14Z"
          stroke="#5C4033"
          strokeWidth="2.5"
          strokeLinejoin="round"
          fill="#6B7F3A"
          fillOpacity="0.2"
        />
        <path
          d="M24 52H64"
          stroke="#5C4033"
          strokeWidth="2"
          strokeLinecap="round"
        />
        <path
          d="M32 42H56"
          stroke="#5C4033"
          strokeWidth="2"
          strokeLinecap="round"
        />
        <circle cx="64" cy="24" r="6" stroke="#D4A574" strokeWidth="2.5" />
      </svg>
    );
  }

  return (
    <svg
      width="88"
      height="88"
      viewBox="0 0 88 88"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <path
        d="M44 68V38"
        stroke="#5C4033"
        strokeWidth="2.5"
        strokeLinecap="round"
      />
      <path
        d="M44 44C44 33 54 26 64 28C64 38 56 46 44 44Z"
        stroke="#5C4033"
        strokeWidth="2.2"
        fill="#6B7F3A"
        fillOpacity="0.3"
      />
      <path
        d="M44 50C44 39 34 32 24 34C24 44 32 52 44 50Z"
        stroke="#5C4033"
        strokeWidth="2.2"
        fill="#6B7F3A"
        fillOpacity="0.3"
      />
      <path
        d="M26 68H62"
        stroke="#5C4033"
        strokeWidth="2.5"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function EmptyState({
  illustration,
  title,
  description,
  action,
}: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center rounded-lg border border-muted/20 bg-cream px-6 py-10 text-center shadow-subtle">
      <Illustration kind={illustration} />
      <h2 className="mt-4 font-display text-xl font-semibold text-soil">
        {title}
      </h2>
      <p className="mt-2 max-w-md text-sm text-muted">{description}</p>
      {action ? <div className="mt-6">{action}</div> : null}
    </div>
  );
}
