export interface SecuritySectionProps {
  onLockNow: () => void;
  onNotify?: (msg: { title: string; desc: string; type: 'success' | 'error' | 'info' }) => void;
}

export function SecuritySection({ onLockNow }: SecuritySectionProps) {
  return <div className="settings-section-pane">
    <h3 className="settings-section-title">Private access</h3>
    <p className="settings-section-subtitle">Your password protects the app and its data. Sessions last 30 days.</p>
    <div className="settings-danger-row"><div><h4>Log out of this device</h4><p className="settings-field-desc">End the server session and return to sign in.</p></div><button className="btn-danger" onClick={onLockNow}>Log Out</button></div>
    <p className="settings-field-desc">Use the local login setup script to replace a forgotten password. Replacing it signs out every device.</p>
  </div>;
}
