import React from 'react';

export interface FieldProps {
  label: string;
  description?: string;
  children: React.ReactNode;
  htmlFor?: string;
  className?: string;
  inline?: boolean;
}

export const Field: React.FC<FieldProps> = ({
  label,
  description,
  children,
  htmlFor,
  className = '',
  inline = true,
}) => {
  return (
    <div className={`settings-field-row ${inline ? 'is-inline' : 'is-stacked'} ${className}`}>
      <div className="settings-field-text">
        <label htmlFor={htmlFor} className="settings-field-label">
          {label}
        </label>
        {description && <p className="settings-field-desc">{description}</p>}
      </div>
      <div className="settings-field-control">{children}</div>
    </div>
  );
};
