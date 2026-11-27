import { SectionHeader } from '../SectionHeader';

export interface SecuritySectionProps {
  onLockNow: () => void;
  onNotify?: (msg: { title: string; desc: string; type: 'success' | 'error' | 'info' }) => void;
}

export function SecuritySection({ onLockNow }: SecuritySectionProps) {
  return <div className="settings-section-pane">
    <SectionHeader title="Private access" description="Your password protects the app and its data. Sessions last 30 days." />
    <div className="settings-card settings-danger-row"><div><h4 className="settings-card-title">Log out of this device</h4><p className="settings-field-desc">End the server session and return to sign in.</p></div><button className="btn-danger" onClick={onLockNow}>Log Out</button></div>
    <p className="settings-field-desc">Use the local login setup script to replace a forgotten password. Replacing it signs out every device.</p>
  </div>;
}
