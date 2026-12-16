import type { Recommendation } from './cloud';

export type ApprovalStatus = 'Pending Review' | 'Approved' | 'Scheduled' | 'Snoozed' | 'Rejected';
export type Risk = 'Low' | 'Medium' | 'High';
export type AuditEvent = { at: string; actor: string; text: string };

export type ReviewMeta = {
  risk: Risk;
  downtime: string;
  rollback: string;
  mlSignal: string;
  signoff: string;
};

// Demo review metadata derived per recommendation; replace with backend values when available.
export function reviewMeta(r: Recommendation): ReviewMeta {
  const risk: Risk = r.priority === 'High' && r.savings > 800 ? 'Medium' : r.confidence >= 90 ? 'Low' : r.priority === 'Low' ? 'Low' : 'Medium';
  return {
    risk,
    downtime: risk === 'Low' ? 'No downtime expected' : 'A brief restart (about 5 minutes) may be needed',
    rollback: risk === 'Low' ? 'A backup is made before any change' : 'You can restore the previous settings with one click',
    mlSignal: r.confidence >= 85 ? 'Usage is consistently lower than expected' : 'Usage differs from the expected pattern',
    signoff: r.savings >= 1000 ? 'Finance team review needed' : '',
  };
}

export function initialAudit(r: Recommendation): AuditEvent[] {
  return [
    { at: 'Oct 4, 14:20', actor: 'Savings check', text: 'Recent usage and cost data support this recommendation' },
    { at: 'Oct 4, 14:21', actor: 'Recent usage', text: reviewMeta(r).mlSignal },
  ];
}

export const rejectReasons = ['Usage changes by season', 'Company or legal rule', 'Managed by another team', 'This recommendation is incorrect'];
export const snoozeOptions = [7, 14, 30];
