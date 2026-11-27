import React from 'react';
import { RoutineSettings } from '../../RoutineSettings';
import { SectionHeader } from '../SectionHeader';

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
      <SectionHeader title="Automated Routines" description="Named mentoring modes you can launch from the sidebar." />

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
