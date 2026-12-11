"use client";

import { Phone } from "lucide-react";
import React from "react";

interface PhoneInputProps {
  value: string;
  onChange: (e164: string) => void;
  placeholder?: string;
  disabled?: boolean;
  id?: string;
}

const COUNTRY_CODE = "+20";

export function normalizeEgyptianInput(raw: string): string {
  const digits = raw.replace(/[^\d+]/g, "");
  if (digits.startsWith("+")) {
    return digits;
  }
  const stripped = digits.replace(/^0+/, "");
  return `${COUNTRY_CODE}${stripped}`;
}

export function PhoneInput({
  value,
  onChange,
  placeholder = "01012345678",
  disabled = false,
  id = "phone-input",
}: PhoneInputProps) {
  const displayLocal = value.startsWith(COUNTRY_CODE)
    ? value.slice(COUNTRY_CODE.length)
    : value;

  const handleChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const raw = e.target.value.replace(/[^\d]/g, "");
    const local = raw.startsWith("0") ? raw.slice(1) : raw;
    onChange(`${COUNTRY_CODE}${local}`);
  };

  return (
    <div
      dir="ltr"
      className="flex h-12 w-full items-center overflow-hidden rounded-md border border-muted/30 bg-cream focus-within:border-soil focus-within:ring-1 focus-within:ring-soil"
    >
      <span className="flex h-full items-center gap-2 border-r border-muted/20 bg-wheat/15 px-3 text-sm font-medium text-soil">
        <Phone className="h-4 w-4 text-soil" strokeWidth={1.75} />
        <span>+20</span>
      </span>
      <input
        id={id}
        type="tel"
        inputMode="numeric"
        autoComplete="tel-national"
        disabled={disabled}
        value={displayLocal}
        onChange={handleChange}
        placeholder={placeholder}
        className="h-full w-full bg-transparent px-3 text-base text-ink placeholder:text-muted/70 focus:outline-none"
      />
    </div>
  );
}
