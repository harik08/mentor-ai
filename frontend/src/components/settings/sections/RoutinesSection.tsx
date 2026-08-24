import React from 'react';
import { RoutineSettings } from '../../RoutineSettings';

export interface RoutinesSectionProps {
  userId: string;
  onRoutinesUpdated?: () => void;
}

export const RoutinesSection: React.FC<RoutinesSectionProps> = ({
  userId,
  onRoutinesUpdated,
}) => {
  return (
    <div className="settings-section-pane">
      <h3 className="settings-section-title">Automated Routines</h3>
      <p className="settings-section-subtitle">
        Configure automated morning briefings, midday focus check-ins, and evening reflection workflows.
      </p>

      <div className="settings-routine-embed">
        <RoutineSettings
          userId={Number(userId)}
          onTriggerRoutine={() => {}}
          onClose={() => { onRoutinesUpdated?.(); }}
        />
      </div>
    </div>
  );
};
