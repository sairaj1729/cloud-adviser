import { useState } from 'react';
import { CalendarClock, Check, Clock3, History, ShieldAlert, ShieldCheck, Undo2, X } from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Textarea } from '@/components/ui/textarea';
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from '@/components/ui/sheet';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { money, getCategoryForRecommendation, type Recommendation } from '@/mockData/cloud';
import { reviewMeta, rejectReasons, snoozeOptions, type ApprovalStatus, type AuditEvent } from '@/mockData/approvals';
import { ProviderBadge } from './AppShell';
import { cn } from '@/lib/utils';
import { plainCloudCopy } from './plainCloudCopy';

export const statusTone: Record<ApprovalStatus, string> = {
  'Pending Review': 'bg-warning/15 text-warning',
  Approved: 'bg-primary/15 text-primary',
  Scheduled: 'bg-accent text-accent-foreground',
  Snoozed: 'bg-muted text-muted-foreground',
  Rejected: 'bg-destructive/15 text-destructive',
};
const riskTone = { Low: 'text-success', Medium: 'text-warning', High: 'text-destructive' };

export function StatusPill({ status }: { status: ApprovalStatus }) {
  const label = status === 'Snoozed' ? 'Set aside' : status === 'Pending Review' ? 'Pending review' : status;
  return <span className={cn('inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium', statusTone[status])}>{label}</span>;
}

type Props = {
  item: Recommendation | null;
  status: ApprovalStatus;
  audit: AuditEvent[];
  onClose: () => void;
  onDecision: (status: ApprovalStatus, text: string) => void;
};

export function ApprovalDrawer({ item, status, audit, onClose, onDecision }: Props) {
  const [mode, setMode] = useState<'none' | 'snooze' | 'reject'>('none');
  const [days, setDays] = useState('14');
  const [reason, setReason] = useState<string>(rejectReasons[0] ?? '');
  const [note, setNote] = useState('');
  const meta = item ? reviewMeta(item) : null;
  const decide = (s: ApprovalStatus, text: string) => { onDecision(s, note.trim() ? `${text} — “${note.trim()}”` : text); setMode('none'); setNote(''); };

  return (
    <Sheet open={!!item} onOpenChange={o => { if (!o) { setMode('none'); onClose(); } }}>
      <SheetContent className="detail-drawer overflow-y-auto w-full sm:max-w-[520px]">
        <SheetHeader>
          <div className="drawer-kicker">REVIEW THIS RECOMMENDATION</div>
          <SheetTitle>{plainCloudCopy(item?.title || '')}</SheetTitle>
          <SheetDescription>Review the suggested change before deciding.</SheetDescription>
        </SheetHeader>
        {item && meta && (
          <div className="drawer-body">
            <div className="flex flex-wrap items-center gap-2">
              <StatusPill status={status} />
              <ProviderBadge provider={item.provider} />
              <span className="text-xs bg-secondary text-foreground px-2 py-0.5 rounded border border-border font-semibold">
                {getCategoryForRecommendation(item)}
              </span>
              {meta.signoff && (
                <span className="text-xs text-muted-foreground">{plainCloudCopy(meta.signoff)}</span>
              )}
            </div>

            <div className="drawer-metrics">
              <div><small>POSSIBLE MONTHLY SAVINGS</small><strong className="text-success">{money(item.savings)}</strong></div>
              <div><small>RISK LEVEL</small><strong className={riskTone[meta.risk]}>{meta.risk}</strong></div>
            </div>

            <div className="drawer-section">
              <h3>Why we suggest it</h3>
              <ul className="space-y-2 text-sm">
                <li className="flex justify-between gap-3"><span className="text-muted-foreground">Recent usage</span><span className="text-right">{plainCloudCopy(meta.mlSignal)}</span></li>
              </ul>
            </div>

            <div className="drawer-section">
              <h3>What to expect</h3>
              <ul className="space-y-2 text-sm">
                <li className="flex gap-2"><ShieldAlert size={15} className={cn('mt-0.5 shrink-0', riskTone[meta.risk])} /> {plainCloudCopy(meta.downtime)}</li>
                <li className="flex gap-2"><Undo2 size={15} className="mt-0.5 shrink-0 text-primary" /> {plainCloudCopy(meta.rollback)}</li>
                <li className="flex gap-2"><ShieldCheck size={15} className="mt-0.5 shrink-0 text-success" /> {plainCloudCopy(item.action)}</li>
              </ul>
            </div>

            <div className="drawer-section">
              <h3>Note for your team</h3>
              <Textarea value={note} onChange={e => setNote(e.target.value)} placeholder="Add a note (optional)" maxLength={300} />
            </div>

            {mode === 'snooze' && (
              <div className="flex gap-2">
                <Select value={days} onValueChange={setDays}><SelectTrigger className="flex-1"><SelectValue /></SelectTrigger><SelectContent>{snoozeOptions.map(d => <SelectItem key={d} value={String(d)}>Set aside for {d} days</SelectItem>)}</SelectContent></Select>
                <Button onClick={() => decide('Snoozed', `Set aside for ${days} days`)}>Save</Button>
              </div>
            )}
            {mode === 'reject' && (
              <div className="flex gap-2">
                <Select value={reason} onValueChange={setReason}><SelectTrigger className="flex-1"><SelectValue /></SelectTrigger><SelectContent>{rejectReasons.map(r => <SelectItem key={r} value={r}>{r}</SelectItem>)}</SelectContent></Select>
                <Button variant="destructive" onClick={() => decide('Rejected', `Rejected: ${reason}`)}>Reject</Button>
              </div>
            )}

            <div className="grid grid-cols-2 gap-2">
              <Button onClick={() => decide('Approved', 'Approved this recommendation')}><Check size={15} /> Approve</Button>
              <Button variant="outline" onClick={() => decide('Scheduled', 'Scheduled for the next maintenance window')}><CalendarClock size={15} /> Schedule change</Button>
              <Button variant="outline" onClick={() => setMode(mode === 'snooze' ? 'none' : 'snooze')}><Clock3 size={15} /> Set aside</Button>
              <Button variant="outline" className="text-destructive" onClick={() => setMode(mode === 'reject' ? 'none' : 'reject')}><X size={15} /> Reject</Button>
            </div>

            <div className="drawer-section">
              <h3 className="flex items-center gap-2"><History size={15} /> Decision history</h3>
              <ol className="space-y-3 border-l border-border pl-4">
                {[...audit].reverse().map((e, i) => (
                  <li key={i} className="text-sm"><div className="text-xs text-muted-foreground">{e.at} · {e.actor}</div><div>{plainCloudCopy(e.text)}</div></li>
                ))}
              </ol>
            </div>
            <div className="drawer-note"><ShieldCheck size={15} className="shrink-0 text-primary" /> Your decision is saved here. Cloud resources are not changed automatically.</div>
          </div>
        )}
      </SheetContent>
    </Sheet>
  );
}
