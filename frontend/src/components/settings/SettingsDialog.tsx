import React, { useState } from 'react';
import { Modal } from '../ui/Modal';
import { useBackClose } from '../../hooks/useBackClose';
import { useMediaQuery } from '../../hooks/useMediaQuery';
import { SettingsNav, type SettingsSectionId } from './SettingsNav';
import { GeneralSection } from './sections/GeneralSection';
import { NotificationsSection } from './sections/NotificationsSection';
import { PersonalizationSection } from './sections/PersonalizationSection';
import { SpeechSection } from './sections/SpeechSection';
import { RoutinesSection } from './sections/RoutinesSection';
import { InsightsSection } from './sections/InsightsSection';
import { SecuritySection } from './sections/SecuritySection';

export interface SettingsDialogProps {
  isOpen: boolean;
  onClose: () => void;
  userId: string;
  initialSection?: SettingsSectionId;
  onOpenLifeAudit: () => void;
  onLockNow: () => void;
  loginRequired?: boolean;
  onClearAllChats?: () => void;
  onRoutinesUpdated?: () => void;
  onNotify?: (msg: { title: string; desc: string; type: 'success' | 'error' | 'info' }) => void;
}

export const SettingsDialog: React.FC<SettingsDialogProps> = ({
  isOpen,
  onClose,
  userId,
  initialSection = 'general',
  onOpenLifeAudit,
  onLockNow,
  loginRequired = true,
  onClearAllChats,
  onRoutinesUpdated,
  onNotify,
}) => {
  const [selectedSection, setSelectedSection] = useState<SettingsSectionId>(initialSection);
  const [mobileViewingSection, setMobileViewingSection] = useState<boolean>(false);
  const [prevProps, setPrevProps] = useState({ isOpen, initialSection });

  if (isOpen !== prevProps.isOpen || initialSection !== prevProps.initialSection) {
    setPrevProps({ isOpen, initialSection });
    if (isOpen) {
      setSelectedSection(initialSection);
      setMobileViewingSection(false);
    }
  }

  const activeSection = selectedSection;
  // On a phone, Back goes from a section to the settings menu first.
  const isPhone = useMediaQuery('(max-width: 640px)');
  useBackClose(isOpen && isPhone && mobileViewingSection, () => setMobileViewingSection(false));

  const handleSelectSection = (id: SettingsSectionId) => {
    setSelectedSection(id);
    setMobileViewingSection(true);
  };

  const renderCurrentSection = () => {
    switch (activeSection) {
      case 'general':
        return <GeneralSection onNotify={onNotify} onClearAllChats={onClearAllChats} />;
      case 'notifications':
        return <NotificationsSection userId={userId} onNotify={onNotify} />;
      case 'personalization':
        return (
          <PersonalizationSection
            userId={userId}
            onOpenLifeAudit={() => {
              onClose();
              onOpenLifeAudit();
            }}
            onNotify={onNotify}
          />
        );
      case 'speech':
        return <SpeechSection onNotify={onNotify} />;
      case 'routines':
        return <RoutinesSection userId={userId} onRoutinesUpdated={onRoutinesUpdated} />;
      case 'insights':
        return <InsightsSection userId={userId} onNotify={onNotify} />;
      case 'security':
        return (
          <SecuritySection
            onLockNow={() => {
              onClose();
              onLockNow();
            }}
            onNotify={onNotify}
          />
        );
      default:
        return null;
    }
  };

  return (
    <Modal isOpen={isOpen} onClose={onClose} size="lg" ariaLabel="Settings dialog">
      <div className="settings-dialog-layout">
        {/* Mobile Header Bar */}
        <div className="settings-dialog-mobile-header">
          {mobileViewingSection ? (
            <button
              className="settings-back-btn"
              onClick={() => setMobileViewingSection(false)}
              aria-label="Back to settings menu"
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <polyline points="15 18 9 12 15 6" />
              </svg>
              <span>Settings</span>
            </button>
          ) : (
            <span className="settings-mobile-title">Settings</span>
          )}
          <button className="settings-close-btn" onClick={onClose} aria-label="Close settings">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>
        </div>

        {/* Desktop Left Rail / Mobile Nav View */}
        <div className={`settings-dialog-sidebar ${mobileViewingSection ? 'is-mobile-hidden' : ''}`}>
          <div className="settings-sidebar-header">
            <h2 className="settings-sidebar-title">Settings</h2>
          </div>
          <SettingsNav
            hideSecurity={!loginRequired}
            activeSection={activeSection} onSelectSection={handleSelectSection} />
        </div>

        {/* Desktop Content Pane / Mobile Section View */}
        <div className={`settings-dialog-content ${!mobileViewingSection ? 'is-mobile-hidden' : ''}`}>
          <div className="settings-dialog-desktop-header">
            <button className="settings-close-btn" onClick={onClose} aria-label="Close settings">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <line x1="18" y1="6" x2="6" y2="18" />
                <line x1="6" y1="6" x2="18" y2="18" />
              </svg>
            </button>
          </div>
          <div className="settings-dialog-body">{renderCurrentSection()}</div>
        </div>
      </div>
    </Modal>
  );
};
