import React, { useState, useEffect } from 'react';
import { 
  Sparkles, Check, Copy, Zap, ShieldCheck,
  ShieldAlert, Terminal, RefreshCw, Layers, TrendingDown,
  Info, CheckCircle2, ChevronRight, X, AlertTriangle
} from 'lucide-react';
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from '@/components/ui/dialog';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { 
  apiGetAIRecommendation, 
  apiUpdateAIRecommendationStatus,
  type AIRecommendationData 
} from '@/config/api';
import { money, getCategoryForRecommendation, getServiceForRecommendation, type Recommendation, type Cloud as CloudType } from '@/mockData/cloud';
import { plainCloudCopy } from './plainCloudCopy';

interface AiRecommendationModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  recommendation: Recommendation | null;
  onApproveSuccess?: (recId: string, updatedAiData: AIRecommendationData) => void;
  onGenerated?: (recId: string, data: AIRecommendationData) => void;
  onNotify?: (msg: string) => void;
}

export function AiRecommendationModal({
  open,
  onOpenChange,
  recommendation,
  onApproveSuccess,
  onGenerated,
  onNotify
}: AiRecommendationModalProps) {
  const [loading, setLoading] = useState<boolean>(false);
  const [aiData, setAiData] = useState<AIRecommendationData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState<boolean>(false);
  const [selectedProvider, setSelectedProvider] = useState<string>('auto');
  const [approving, setApproving] = useState<boolean>(false);

  // When modal opens or recommendation changes, initialize or fetch AI analysis
  useEffect(() => {
    if (!open || !recommendation) {
      setAiData(null);
      setError(null);
      setCopied(false);
      return;
    }

    // Check if recommendation already has pre-cached AI data
    if (recommendation.ai_recommendation) {
      setAiData(recommendation.ai_recommendation);
      setError(null);
    } else {
      // Fetch live AI recommendation
      fetchAi(selectedProvider);
    }
  }, [open, recommendation]);

  const fetchAi = async (provider: string = 'auto') => {
    if (!recommendation) return;
    setLoading(true);
    setError(null);

    const resourceId = recommendation.resource_id || recommendation.resource || recommendation.id;
    const findingId = recommendation.id;

    try {
      const data = await apiGetAIRecommendation(
        resourceId, 
        findingId, 
        provider === 'auto' ? undefined : provider
      );
      setAiData(data);
      if (onGenerated && recommendation) {
        onGenerated(recommendation.id, data);
      }
      if (onNotify) {
        onNotify('AI recommendation is ready.');
      }
    } catch (err: any) {
      console.error('Failed to generate AI recommendation:', err);
      setError(err?.message || 'Failed to generate AI recommendation. Please check your connection.');
    } finally {
      setLoading(false);
    }
  };

  const handleCopyCommand = (command: string) => {
    if (!command) return;
    navigator.clipboard.writeText(command);
    setCopied(true);
    setTimeout(() => setCopied(false), 2500);
    if (onNotify) onNotify('Command copied.');
  };

  const handleApprove = async () => {
    if (!recommendation || !aiData) return;
    setApproving(true);
    const resourceId = aiData.resource_id || recommendation.resource_id || recommendation.resource;
    try {
      await apiUpdateAIRecommendationStatus(resourceId, 'APPROVED');
      const updated: AIRecommendationData = { ...aiData, status: 'APPROVED' };
      setAiData(updated);
      if (onApproveSuccess) {
        onApproveSuccess(recommendation.id, updated);
      }
      if (onNotify) {
        onNotify('AI recommendation approved.');
      }
    } catch (err: any) {
      console.error('Approval failed:', err);
      if (onNotify) onNotify(`Approval error: ${err?.message || 'Could not update status'}`);
    } finally {
      setApproving(false);
    }
  };

  if (!recommendation) return null;

  const currentCost = aiData?.current_monthly_cost || recommendation.cost || 0;
  const savings = aiData?.estimated_monthly_savings || recommendation.savings || 0;
  const savingsPct = aiData?.estimated_savings_percentage || (currentCost > 0 ? Math.round((savings / currentCost) * 100) : 0);
  const isApproved = aiData?.status === 'APPROVED';

  const getRiskBadge = (risk: string) => {
    const r = (risk || 'LOW').toUpperCase();
    if (r === 'HIGH') {
      return (
        <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-red-500/10 text-red-400 border border-red-500/20">
          <ShieldAlert size={13} className="text-red-400" /> High risk
        </span>
      );
    }
    if (r === 'MEDIUM') {
      return (
        <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-amber-500/10 text-amber-400 border border-amber-500/20">
          <AlertTriangle size={13} className="text-amber-400" /> Medium risk
        </span>
      );
    }
    return (
      <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
        <ShieldCheck size={13} className="text-emerald-400" /> Low risk
      </span>
    );
  };

  const getActionBadge = (action: string) => {
    const a = (action || 'RIGHTSIZE').toUpperCase();
    const labels: Record<string, string> = {
      RIGHTSIZE: 'Resize',
      TERMINATE: 'Remove',
      STOP: 'Stop',
      STORAGE_DOWNGRADE: 'Use lower-cost storage',
      NO_ACTION: 'No change',
    };
    const label = labels[a] || a;
    return (
      <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded text-xs font-bold tracking-wide uppercase bg-primary/10 text-primary border border-primary/20">
        <Zap size={11} /> {label}
      </span>
    );
  };

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-2xl sm:max-w-3xl border-border bg-card shadow-2xl p-0 overflow-hidden rounded-xl">
        {/* Glow Header */}
        <div className="relative border-b border-border bg-gradient-to-r from-primary/10 via-background to-secondary/30 p-6 sm:p-7">
          <div className="flex flex-wrap items-center justify-between gap-3 mb-2">
            <div className="flex items-center gap-2">
              <span className="flex items-center justify-center w-8 h-8 rounded-lg bg-primary/20 text-primary border border-primary/30 shadow-sm">
                <Sparkles size={16} className="text-primary animate-pulse" />
              </span>
              <span className="text-[11px] font-mono uppercase tracking-wider font-bold text-primary">
                AI recommendation
              </span>
            </div>

            {/* Provider Switcher Selector */}
            <div className="flex items-center gap-2">
              <Select 
                value={selectedProvider} 
                onValueChange={(val) => {
                  setSelectedProvider(val);
                  fetchAi(val);
                }}
              >
                <SelectTrigger className="h-8 text-xs font-medium bg-card/80 border-border w-[180px]" aria-label="Choose AI provider">
                  <SelectValue placeholder="AI provider" />
                </SelectTrigger>
                <SelectContent className="bg-card border-border">
                  <SelectItem value="auto">Auto (recommended)</SelectItem>
                  <SelectItem value="openrouter">OpenRouter</SelectItem>
                  <SelectItem value="groq">Groq</SelectItem>
                  <SelectItem value="gemini">Gemini</SelectItem>
                  <SelectItem value="mock">Built-in rules</SelectItem>
                </SelectContent>
              </Select>

              <Button 
                variant="ghost" 
                size="icon" 
                className="h-8 w-8 text-muted-foreground hover:text-foreground hover:bg-accent/40"
                onClick={() => fetchAi(selectedProvider)}
                disabled={loading}
                title="Refresh AI recommendation"
              >
                <RefreshCw size={14} className={loading ? 'animate-spin text-primary' : ''} />
              </Button>
            </div>
          </div>

          <DialogTitle className="text-xl sm:text-2xl font-bold tracking-tight text-foreground flex flex-wrap items-center gap-2.5">
            <span>{plainCloudCopy(recommendation.title)}</span>
            <Badge variant="outline" className="text-xs uppercase font-mono px-2 py-0.5 border-border">
              {recommendation.provider}
            </Badge>
          </DialogTitle>
          <DialogDescription className="text-xs text-muted-foreground mt-1 flex flex-wrap items-center gap-2">
            <span className="text-foreground/90 font-medium">{getServiceForRecommendation(aiData || recommendation)}</span>
            <span>·</span>
            <span className="text-[10px] bg-secondary/90 text-foreground px-2 py-0.5 rounded border border-border font-semibold">
              {getCategoryForRecommendation(aiData || recommendation)}
            </span>
            <span>·</span>
            <button
              type="button"
              onClick={() => {
                navigator.clipboard.writeText(recommendation.id);
                if (onNotify) onNotify('Resource ID copied.');
              }}
              className="inline-flex items-center gap-1 font-mono text-[11px] text-muted-foreground hover:text-foreground"
              title={`Copy resource ID: ${recommendation.id}`}
            >
              <Copy size={11} />
              <span>Copy resource ID</span>
            </button>
          </DialogDescription>
        </div>

        {/* Content Body */}
        <div className="p-6 sm:p-7 space-y-6 max-h-[72vh] overflow-y-auto custom-scrollbar">
          {loading ? (
            <div className="py-14 flex flex-col items-center justify-center text-center space-y-4">
              <div className="relative">
                <div className="w-14 h-14 rounded-2xl bg-primary/10 border border-primary/30 flex items-center justify-center shadow-lg animate-pulse">
                  <Sparkles size={28} className="text-primary animate-spin" />
                </div>
              </div>
              <div>
                <h4 className="text-sm font-semibold text-foreground">Reviewing usage...</h4>
                <p className="text-xs text-muted-foreground max-w-sm mt-1">
                  Checking recent resource use.
                </p>
              </div>
            </div>
          ) : error ? (
            <div className="p-4 rounded-lg bg-destructive/10 border border-destructive/20 text-destructive space-y-2">
              <div className="flex items-center gap-2 font-semibold text-sm">
                <AlertTriangle size={16} /> Couldn't load the AI recommendation
              </div>
              <p className="text-xs opacity-90">Try again. If the problem continues, check the service connection.</p>
              <details className="text-xs opacity-80">
                <summary className="cursor-pointer">Error details</summary>
                <p className="mt-1 break-words">{error}</p>
              </details>
              <Button size="sm" variant="outline" onClick={() => fetchAi(selectedProvider)} className="mt-2 text-xs">
                Try again
              </Button>
            </div>
          ) : aiData ? (
            <>
              {/* Top 3 KPI Grid */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                {/* 1. Proposed Action & Sizing */}
                <div className="p-4 rounded-xl border border-border bg-card/60 shadow-sm flex flex-col justify-between">
                  <span className="text-[10px] font-mono uppercase tracking-wider text-muted-foreground font-bold flex items-center justify-between">
                    SUGGESTED CHANGE
                    {getActionBadge(aiData.action)}
                  </span>
                  <div className="mt-3 space-y-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <span className="w-16 shrink-0 text-[10px] text-muted-foreground">Current</span>
                      <span className="truncate text-xs font-mono text-muted-foreground line-through">
                        {aiData.current_sku || 'Not listed'}
                      </span>
                    </div>
                    <div className="flex items-center gap-2 min-w-0">
                      <span className="w-16 shrink-0 text-[10px] text-muted-foreground">Suggested</span>
                      <span className="truncate text-xs font-mono font-semibold text-primary">
                        {aiData.target_sku || (
                          aiData.action.toUpperCase() === 'STOP' ? 'Stop resource' :
                          aiData.action.toUpperCase() === 'NO_ACTION' ? 'No change' :
                          'Remove resource'
                        )}
                      </span>
                    </div>
                  </div>
                </div>

                {/* 2. Projected Financial Impact */}
                <div className="p-4 rounded-xl border border-border bg-card/60 shadow-sm flex flex-col justify-between">
                  <span className="text-[10px] font-mono uppercase tracking-wider text-muted-foreground font-bold">
                    POSSIBLE SAVINGS PER MONTH
                  </span>
                  <div className="mt-2">
                    <div className="flex items-baseline gap-1.5">
                      <span className="text-2xl font-bold text-emerald-400">
                        {money(savings)}
                      </span>
                    </div>
                    <span className="text-[11px] font-semibold text-emerald-500/90 flex items-center gap-1 mt-0.5">
                      <TrendingDown size={12} /> About {savingsPct}% of current cost
                    </span>
                  </div>
                </div>

                {/* 3. Operational Risk Level */}
                <div className="p-4 rounded-xl border border-border bg-card/60 shadow-sm flex flex-col justify-between">
                  <span className="text-[10px] font-mono uppercase tracking-wider text-muted-foreground font-bold">
                  RISK TO SERVICES
                  </span>
                  <div className="mt-2 flex items-center justify-between">
                    <div>{getRiskBadge(aiData.risk_level)}</div>
                    <span className="text-[10px] text-muted-foreground font-mono">
                      {isApproved ? 'Approved' : 'Pending review'}
                    </span>
                  </div>
                </div>
              </div>

              {/* Technical Justification Section */}
              <div className="p-4 rounded-xl border border-border bg-secondary/20 space-y-2">
                <div className="flex items-center gap-2 text-xs font-bold text-foreground">
                  <Info size={15} className="text-primary" />
                  <span>Why this is suggested</span>
                </div>
                <p className="text-xs sm:text-sm text-foreground/90 leading-relaxed pl-6">
                  {plainCloudCopy(aiData.justification)}
                </p>
              </div>

              {/* Remediation Steps Checklist */}
              {aiData.remediation_steps && aiData.remediation_steps.length > 0 && (
                <div className="space-y-2.5">
                  <h4 className="text-xs font-mono font-bold uppercase tracking-wider text-muted-foreground flex items-center gap-2">
                    <Layers size={14} className="text-primary" />
                    Steps to make this change
                  </h4>
                  <div className="grid gap-2 pl-1">
                    {aiData.remediation_steps.map((step, idx) => (
                      <div 
                        key={idx} 
                        className="flex items-start gap-2.5 text-xs text-foreground/90 p-2.5 rounded-lg border border-border/70 bg-card/40"
                      >
                        <span className="flex items-center justify-center w-5 h-5 rounded-full bg-primary/10 text-primary text-[10px] font-bold shrink-0 mt-0.5">
                          {idx + 1}
                        </span>
                        <span className="leading-snug">{plainCloudCopy(step)}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Copyable CLI Command Box */}
              {aiData.remediation_command && (
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-mono font-bold uppercase tracking-wider text-muted-foreground flex items-center gap-1.5">
                      <Terminal size={14} className="text-primary" />
                    Command for cloud admins
                    </span>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => handleCopyCommand(aiData.remediation_command || '')}
                      className="h-7 text-xs gap-1.5 text-primary hover:bg-primary/10"
                    >
                      {copied ? (
                        <>
                          <Check size={13} className="text-emerald-400" />
                          <span className="text-emerald-400 font-semibold">Copied!</span>
                        </>
                      ) : (
                        <>
                          <Copy size={13} />
                          <span>Copy command</span>
                        </>
                      )}
                    </Button>
                  </div>
                  <div className="relative rounded-lg bg-zinc-950 p-3.5 border border-zinc-800 text-zinc-100 font-mono text-xs overflow-x-auto shadow-inner leading-relaxed">
                    <code>{aiData.remediation_command}</code>
                  </div>
                </div>
              )}

            </>
          ) : (
            <div className="py-8 text-center text-xs text-muted-foreground">
              Get an AI recommendation for this resource.
            </div>
          )}
        </div>

        {/* Modal Footer Toolbar */}
        <div className="border-t border-border bg-card p-4 sm:p-5 flex flex-wrap items-center justify-between gap-3">
          <p className="text-[11px] text-muted-foreground">
            Approval does not change your cloud resources.
          </p>
          <Button 
            variant="ghost" 
            size="sm" 
            onClick={() => onOpenChange(false)}
            className="text-muted-foreground hover:text-foreground text-xs"
          >
            Close
          </Button>

          <div className="flex items-center gap-2">
            <Button
              variant={isApproved ? 'secondary' : 'default'}
              size="sm"
              disabled={approving || isApproved}
              onClick={handleApprove}
              className="text-xs font-semibold gap-1.5 shadow-sm"
            >
              {approving ? (
                <RefreshCw size={13} className="animate-spin" />
              ) : isApproved ? (
                <CheckCircle2 size={13} className="text-emerald-400" />
              ) : (
                <Check size={13} />
              )}
              {              isApproved ? 'AI recommendation approved' : 'Approve recommendation'}
            </Button>
          </div>
        </div>
      </DialogContent>
    </Dialog>
  );
}
