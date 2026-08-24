import React from 'react';

export interface SegmentOption<T extends string> {
  value: T;
  label: React.ReactNode;
  icon?: React.ReactNode;
}

export interface SegmentedControlProps<T extends string> {
  options: SegmentOption<T>[];
  value: T;
  onChange: (value: T) => void;
  ariaLabel?: string;
  className?: string;
}

export function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
  ariaLabel = 'Options',
  className = '',
}: SegmentedControlProps<T>) {
  return (
    <div className={`segmented-control ${className}`} role="radiogroup" aria-label={ariaLabel}>
      {options.map((opt) => {
        const isSelected = opt.value === value;
        return (
          <button
            key={opt.value}
            type="button"
            role="radio"
            aria-checked={isSelected}
            className={`segmented-control-item ${isSelected ? 'is-active' : ''}`}
            onClick={() => onChange(opt.value)}
          >
            {opt.icon && <span className="segmented-icon">{opt.icon}</span>}
            <span className="segmented-label">{opt.label}</span>
          </button>
        );
      })}
    </div>
  );
}
