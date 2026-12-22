import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Check,
  CheckCircle2,
  Database,
  Edit3,
  GitBranch,
  Layers,
  Plus,
  RefreshCw,
  Server,
  ShieldAlert,
  Sparkles,
  Trash2,
  Upload,
  X,
} from 'lucide-react';
import { Button } from '@/components/ui/button';
import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs';
import { Textarea } from '@/components/ui/textarea';
import { useCloudApp } from './AppShell';
import {
  apiCreateDRScenario,
  apiCreateDRService,
  apiDecideDRRecommendation,
  apiDeleteDRService,
  apiEvaluateDRWithAI,
  apiGetDROverview,
  apiImportDRServices,
  apiListDRAssessments,
  apiListDRRecommendations,
  apiListDRScenarios,
  apiListDRServices,
  apiUpdateDRScenario,
  apiUpdateDRService,
  apiUpsertDRAssessment,
  type DRAssessment,
  type DRBulkImportSummary,
  type DRBusinessService,
  type DROverview,
  type DRRecoveryRecommendation,
  type DRScenario,
} from '@/config/api';
import { cn } from '@/lib/utils';

const EMPTY_SERVICE_FORM = {
  name: '',
  description: '',
  infrastructure_type: 'cloud' as 'cloud' | 'on_premises' | 'hybrid',
  provider: 'AWS',
  business_impact: 'high' as 'low' | 'medium' | 'high' | 'critical',
  revenue_contribution_hourly: 1000,
  dependencies: [] as string[],
  rto_hours: 4,
  expected_restoration_hours: 2,
  estimated_restoration_cost: 500,
  backup_arrangement: '',
  has_backup_replica: false,
};

const EMPTY_SCENARIO_FORM = {
  name: '',
  disaster_type: 'Infrastructure Failure',
  location: 'us-east-1 / Primary DC',
  description: '',
  status: 'active' as 'active' | 'monitoring' | 'contained' | 'resolved',
  affected_service_ids: [] as string[],
};

const PRIORITY_BADGE: Record<string, string> = {
  Critical: 'bg-destructive/15 text-destructive border-destructive/30',
  High: 'bg-warning/15 text-warning border-warning/30',
  Medium: 'bg-primary/15 text-primary border-primary/30',
  Low: 'bg-muted text-muted-foreground border-border',
};

export function DisasterRecoveryView() {
  const { notify, user } = useCloudApp();
  const [tab, setTab] = useState('overview');
  const [loading, setLoading] = useState(true);
  const [hasLoadedOnce, setHasLoadedOnce] = useState(false);

  const [overview, setOverview] = useState<DROverview | null>(null);
  const [services, setServices] = useState<DRBusinessService[]>([]);
  const [scenarios, setScenarios] = useState<DRScenario[]>([]);
  const [selectedScenarioId, setSelectedScenarioId] = useState<string>('');
  const [assessments, setAssessments] = useState<DRAssessment[]>([]);
  const [recommendations, setRecommendations] = useState<DRRecoveryRecommendation[]>([]);

  // Service modal state
  const [serviceModalOpen, setServiceModalOpen] = useState(false);
  const [editingService, setEditingService] = useState<DRBusinessService | null>(null);
  const [viewingService, setViewingService] = useState<DRBusinessService | null>(null);
  const [serviceForm, setServiceForm] = useState({ ...EMPTY_SERVICE_FORM });

  // Scenario modal state
  const [scenarioModalOpen, setScenarioModalOpen] = useState(false);
  const [editingScenario, setEditingScenario] = useState<DRScenario | null>(null);
  const [scenarioForm, setScenarioForm] = useState({ ...EMPTY_SCENARIO_FORM });

  // Assessment drawer/modal state
  const [assessingServiceId, setAssessingServiceId] = useState<string | null>(null);
  const [assessmentForm, setAssessmentForm] = useState({
    damage_severity: 'moderate' as DRAssessment['damage_severity'],
    availability: 'down' as DRAssessment['availability'],
    backup_availability: 'available' as DRAssessment['backup_availability'],
    updated_restoration_hours: '',
    updated_restoration_cost: '',
    notes: '',
  });

  const [aiLoading, setAiLoading] = useState(false);

  // Bulk JSON Import modal state
  const [importModalOpen, setImportModalOpen] = useState(false);
  const [importFile, setImportFile] = useState<File | null>(null);
  const [importPreview, setImportPreview] = useState<any[]>([]);
  const [importParseError, setImportParseError] = useState<string | null>(null);
  const [importSummary, setImportSummary] = useState<DRBulkImportSummary | null>(null);
  const [importing, setImporting] = useState(false);

  const refreshAll = async (scenarioIdToKeep?: string) => {
    setLoading(true);
    try {
      const [ov, svcs, scs] = await Promise.all([
        apiGetDROverview(),
        apiListDRServices(),
        apiListDRScenarios(),
      ]);
      setOverview(ov);
      setServices(svcs);
      setScenarios(scs);

      const targetSc = scenarioIdToKeep || selectedScenarioId || scs[0]?.id || '';
      setSelectedScenarioId(targetSc);
      if (targetSc) {
        const [assmts, recs] = await Promise.all([
          apiListDRAssessments(targetSc),
          apiListDRRecommendations(targetSc),
        ]);
        setAssessments(assmts);
        setRecommendations(recs);
      } else {
        setAssessments([]);
        setRecommendations([]);
      }
    } catch (err: any) {
      notify(`Failed to load Disaster Recovery data: ${err?.message || 'Unknown error'}`);
    } finally {
      setLoading(false);
      setHasLoadedOnce(true);
    }
  };

  useEffect(() => {
    setSelectedScenarioId('');
    refreshAll('');
  }, [user?.id]);

  const handleSelectScenario = async (scId: string) => {
    setSelectedScenarioId(scId);
    try {
      const [assmts, recs] = await Promise.all([
        apiListDRAssessments(scId),
        apiListDRRecommendations(scId),
      ]);
      setAssessments(assmts);
      setRecommendations(recs);
    } catch (err: any) {
      notify(`Failed to load scenario details: ${err?.message || 'Unknown error'}`);
    }
  };

  const openCreateService = () => {
    setEditingService(null);
    setServiceForm({ ...EMPTY_SERVICE_FORM });
    setServiceModalOpen(true);
  };

  const openEditService = (svc: DRBusinessService) => {
    setEditingService(svc);
    setServiceForm({
      name: svc.name,
      description: svc.description,
      infrastructure_type: svc.infrastructure_type,
      provider: svc.provider || '',
      business_impact: svc.business_impact,
      revenue_contribution_hourly: svc.revenue_contribution_hourly,
      dependencies: svc.dependencies || [],
      rto_hours: svc.rto_hours,
      expected_restoration_hours: svc.expected_restoration_hours,
      estimated_restoration_cost: svc.estimated_restoration_cost,
      backup_arrangement: svc.backup_arrangement,
      has_backup_replica: svc.has_backup_replica,
    });
    setServiceModalOpen(true);
  };

  const handleSaveService = async () => {
    try {
      const payload = {
        ...serviceForm,
        provider: serviceForm.infrastructure_type === 'on_premises' ? 'On-Premises' : serviceForm.provider || null,
      };
      if (editingService) {
        await apiUpdateDRService(editingService.id, payload);
        notify(`Service "${serviceForm.name}" updated.`);
      } else {
        await apiCreateDRService(payload);
        notify(`Service "${serviceForm.name}" registered.`);
      }
      setServiceModalOpen(false);
      await refreshAll();
    } catch (err: any) {
      notify(`Service error: ${err?.message || 'Validation failed'}`);
    }
  };

  const handleDeleteService = async (svc: DRBusinessService) => {
    try {
      await apiDeleteDRService(svc.id);
      notify(`Service "${svc.name}" deleted.`);
      await refreshAll();
    } catch (err: any) {
      notify(`Delete failed: ${err?.message || 'Unknown error'}`);
    }
  };

  const openCreateScenario = () => {
    setEditingScenario(null);
    setScenarioForm({ ...EMPTY_SCENARIO_FORM });
    setScenarioModalOpen(true);
  };

  const openEditScenario = (sc: DRScenario) => {
    setEditingScenario(sc);
    setScenarioForm({
      name: sc.name,
      disaster_type: sc.disaster_type,
      location: sc.location,
      description: sc.description,
      status: sc.status,
      affected_service_ids: sc.affected_service_ids || [],
    });
    setScenarioModalOpen(true);
  };

  const handleSaveScenario = async () => {
    if (scenarioForm.affected_service_ids.length === 0) {
      notify('Select at least one affected service from the Service Registry.');
      return;
    }
    try {
      if (editingScenario) {
        const updated = await apiUpdateDRScenario(editingScenario.id, scenarioForm);
        notify(`Disaster scenario "${updated.name}" updated and recovery plan recalculated.`);
        setScenarioModalOpen(false);
        setEditingScenario(null);
        await refreshAll(updated.id);
      } else {
        const created = await apiCreateDRScenario(scenarioForm);
        notify(`Disaster scenario "${created.name}" created and recovery plan calculated.`);
        setScenarioModalOpen(false);
        setScenarioForm({ ...EMPTY_SCENARIO_FORM });
        setTab('recommendations');
        await refreshAll(created.id);
      }
    } catch (err: any) {
      notify(`Scenario error: ${err?.message || 'Failed to save scenario'}`);
    }
  };

  const handleUpdateScenarioStatus = async (scenarioId: string, newStatus: DRScenario['status']) => {
    try {
      await apiUpdateDRScenario(scenarioId, { status: newStatus });
      notify(`Scenario status updated to "${newStatus}".`);
      await refreshAll(scenarioId);
    } catch (err: any) {
      notify(`Status update failed: ${err?.message || 'Unknown error'}`);
    }
  };

  const openAssessment = (svcId: string) => {
    const existing = assessments.find(a => a.service_id === svcId);
    setAssessingServiceId(svcId);
    setAssessmentForm({
      damage_severity: existing?.damage_severity || 'moderate',
      availability: existing?.availability || 'down',
      backup_availability: existing?.backup_availability || 'available',
      updated_restoration_hours: existing?.updated_restoration_hours != null ? String(existing.updated_restoration_hours) : '',
      updated_restoration_cost: existing?.updated_restoration_cost != null ? String(existing.updated_restoration_cost) : '',
      notes: existing?.notes || '',
    });
  };

  const handleSaveAssessment = async () => {
    if (!selectedScenarioId || !assessingServiceId) return;
    try {
      await apiUpsertDRAssessment(selectedScenarioId, {
        service_id: assessingServiceId,
        damage_severity: assessmentForm.damage_severity,
        availability: assessmentForm.availability,
        backup_availability: assessmentForm.backup_availability,
        updated_restoration_hours: assessmentForm.updated_restoration_hours ? Number(assessmentForm.updated_restoration_hours) : null,
        updated_restoration_cost: assessmentForm.updated_restoration_cost ? Number(assessmentForm.updated_restoration_cost) : null,
        notes: assessmentForm.notes,
      });
      notify('Assessment updated and recovery priorities recalculated.');
      setAssessingServiceId(null);
      await refreshAll(selectedScenarioId);
    } catch (err: any) {
      notify(`Assessment error: ${err?.message || 'Failed to save assessment'}`);
    }
  };

  const handleAiEvaluate = async () => {
    if (!selectedScenarioId) return;
    setAiLoading(true);
    try {
      const res = await apiEvaluateDRWithAI(selectedScenarioId);
      setRecommendations(res.recommendations);
      notify(`AI-assisted evaluation completed via ${res.provider_used} (${res.model_used}).`);
    } catch (err: any) {
      notify(`AI evaluation failed: ${err?.message || 'Provider unavailable'}`);
    } finally {
      setAiLoading(false);
    }
  };

  const handleDecision = async (recId: string, decision: 'approved' | 'rejected') => {
    try {
      await apiDecideDRRecommendation(recId, decision, `Recorded via Disaster Recovery Console (${decision})`);
      notify(`Recommendation marked as ${decision} (tracking only; no infrastructure changes executed).`);
      await refreshAll(selectedScenarioId);
    } catch (err: any) {
      notify(`Decision error: ${err?.message || 'Could not update decision'}`);
    }
  };

  const openImportModal = () => {
    setImportFile(null);
    setImportPreview([]);
    setImportParseError(null);
    setImportSummary(null);
    setImportModalOpen(true);
  };

  const handleImportFileSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0] || null;
    setImportFile(file);
    setImportPreview([]);
    setImportParseError(null);
    setImportSummary(null);
    if (!file) return;

    try {
      const text = await file.text();
      const parsed = JSON.parse(text);
      const items = Array.isArray(parsed) ? parsed : Array.isArray(parsed?.services) ? parsed.services : null;
      if (!items) {
        setImportParseError('JSON must be an array of services or an object with a "services" array.');
        return;
      }
      setImportPreview(items);
    } catch (err: any) {
      setImportParseError(`Invalid JSON file: ${err?.message || 'Unable to parse JSON'}`);
    }
  };

  const handleConfirmImport = async () => {
    if (!importFile) return;
    setImporting(true);
    setImportParseError(null);
    try {
      const summary = await apiImportDRServices(importFile);
      setImportSummary(summary);
      notify(`Imported ${summary.imported_count} of ${summary.total_received} service(s).`);
      if (summary.imported_count > 0) {
        await refreshAll();
      }
    } catch (err: any) {
      setImportParseError(err?.message || 'Import request failed.');
    } finally {
      setImporting(false);
    }
  };

  const activeScenario = scenarios.find(s => s.id === selectedScenarioId) || null;
  const serviceNameById = Object.fromEntries(services.map(s => [s.id, s.name]));

  return (
    <div className="view-stack space-y-6">
      {/* Top Action Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight flex items-center gap-2">
            <ShieldAlert size={20} className="text-destructive" />
            Disaster Recovery & Business Continuity
          </h1>
          <p className="text-sm text-muted-foreground">
            Dependency-aware recovery sequencing across Cloud and On-Premises services. Decisions are tracking-only.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" size="sm" onClick={() => refreshAll()} disabled={loading}>
            <RefreshCw size={14} className={cn(loading && 'animate-spin')} />
            Refresh
          </Button>
          <Button variant="outline" size="sm" onClick={openImportModal}>
            <Upload size={14} /> Import JSON
          </Button>
          <Button variant="outline" size="sm" onClick={openCreateService}>
            <Plus size={14} /> Register Service
          </Button>
          <Button size="sm" onClick={openCreateScenario} disabled={services.length === 0}>
            <AlertTriangle size={14} /> Create Disaster Scenario
          </Button>
        </div>
      </div>

      {!hasLoadedOnce && loading ? (
        <Card>
          <CardContent className="py-12 text-center text-sm text-muted-foreground flex items-center justify-center gap-2">
            <RefreshCw size={16} className="animate-spin" />
            Loading Disaster Recovery workspace...
          </CardContent>
        </Card>
      ) : (
      <Tabs value={tab} onValueChange={setTab} className="space-y-4">
        <TabsList>
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="services">Service Registry ({services.length})</TabsTrigger>
          <TabsTrigger value="scenarios">Scenarios & Assessments ({scenarios.length})</TabsTrigger>
          <TabsTrigger value="recommendations">Recovery Plan ({recommendations.length})</TabsTrigger>
        </TabsList>

        {/* A. OVERVIEW */}
        <TabsContent value="overview" className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            <Card>
              <CardHeader className="pb-2">
                <CardDescription>Total Registered Services</CardDescription>
                <CardTitle className="text-2xl">{overview?.total_services ?? 0}</CardTitle>
              </CardHeader>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <CardDescription>Affected Services</CardDescription>
                <CardTitle className="text-2xl text-warning">{overview?.affected_services ?? 0}</CardTitle>
              </CardHeader>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <CardDescription>Critical Services</CardDescription>
                <CardTitle className="text-2xl text-destructive">{overview?.critical_services ?? 0}</CardTitle>
              </CardHeader>
            </Card>
            <Card>
              <CardHeader className="pb-2">
                <CardDescription>Active Disaster Scenarios</CardDescription>
                <CardTitle className="text-2xl text-primary">{overview?.active_scenarios ?? 0}</CardTitle>
              </CardHeader>
            </Card>
          </div>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Provisional Priority Scoring Weights</CardTitle>
              <CardDescription>
                Configurable initial assumptions (sum = 100%). Combined with directed dependency constraints to sequence recovery.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-2">
              {Object.entries(overview?.weights_config || {}).map(([k, v]) => (
                <Badge key={k} variant="outline" className="text-xs py-1 px-2.5">
                  {k.replace(/_/g, ' ')}: {Math.round(v * 100)}%
                </Badge>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader className="flex flex-row items-center justify-between">
              <div>
                <CardTitle className="text-base">Latest Recovery Recommendations</CardTitle>
                <CardDescription>Top prioritized recovery actions across active scenarios</CardDescription>
              </div>
              <Button size="sm" variant="outline" onClick={() => setTab('recommendations')}>
                Open Recovery Plan <ArrowRight size={14} />
              </Button>
            </CardHeader>
            <CardContent>
              {(!overview?.latest_recommendations || overview.latest_recommendations.length === 0) ? (
                <p className="text-sm text-muted-foreground">
                  No recovery recommendations yet. Register business services and create a disaster scenario to generate a recovery sequence.
                </p>
              ) : (
                <div className="space-y-2">
                  {overview.latest_recommendations.slice(0, 5).map(rec => (
                    <div key={rec.id} className="flex flex-wrap items-center justify-between gap-2 p-3 rounded-lg border border-border">
                      <div className="flex items-center gap-3">
                        <span className="font-mono text-xs px-2 py-0.5 rounded bg-muted">#{rec.recovery_sequence}</span>
                        <div>
                          <div className="font-medium text-sm">{rec.service_name}</div>
                          <div className="text-xs text-muted-foreground">{rec.priority_explanation}</div>
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <Badge className={cn('border', PRIORITY_BADGE[rec.priority_category])}>
                          {rec.priority_category} ({rec.priority_score.toFixed(2)})
                        </Badge>
                        <Badge variant="outline">{rec.decision_status}</Badge>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </TabsContent>

        {/* B. SERVICE REGISTRY */}
        <TabsContent value="services" className="space-y-4">
          <div className="flex items-center justify-between">
            <p className="text-sm text-muted-foreground">
              Register Cloud and On-Premises applications, RTOs, backup arrangements, and upstream dependencies.
            </p>
            <div className="flex items-center gap-2">
              <Button size="sm" variant="outline" onClick={openImportModal}>
                <Upload size={14} /> Import JSON
              </Button>
              <Button size="sm" onClick={openCreateService}>
                <Plus size={14} /> Add Service
              </Button>
            </div>
          </div>

          {services.length === 0 ? (
            <Card>
              <CardContent className="py-8 text-center text-sm text-muted-foreground">
                No business services registered yet. Click <strong>Add Service</strong> to register your first database, website, or application.
              </CardContent>
            </Card>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {services.map(svc => (
                <Card key={svc.id}>
                  <CardHeader className="pb-2">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <CardTitle className="text-base flex items-center gap-2">
                          {svc.infrastructure_type === 'on_premises' ? <Server size={15} /> : <Database size={15} />}
                          {svc.name}
                        </CardTitle>
                        <CardDescription>
                          {svc.infrastructure_type.replace('_', '-')} {svc.provider ? `· ${svc.provider}` : ''}
                        </CardDescription>
                      </div>
                      <Badge variant="outline" className="capitalize">{svc.business_impact}</Badge>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-3 text-xs">
                    <p className="text-muted-foreground">{svc.description || 'No description provided.'}</p>
                    <div className="grid grid-cols-3 gap-2 p-2 rounded bg-muted/40">
                      <div><span className="text-muted-foreground block">RTO</span><strong>{svc.rto_hours}h</strong></div>
                      <div><span className="text-muted-foreground block">Est. Restore</span><strong>{svc.expected_restoration_hours}h</strong></div>
                      <div><span className="text-muted-foreground block">Est. Cost</span><strong>${svc.estimated_restoration_cost.toLocaleString()}</strong></div>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <GitBranch size={13} className="text-muted-foreground" />
                      <span className="text-muted-foreground">Depends on:</span>
                      {svc.dependencies.length === 0 ? (
                        <span>None (Root service)</span>
                      ) : (
                        svc.dependencies.map(depId => (
                          <Badge key={depId} variant="secondary" className="text-[11px]">
                            {serviceNameById[depId] || depId}
                          </Badge>
                        ))
                      )}
                    </div>
                    <div className="flex items-center justify-between pt-2 border-t border-border">
                      <span className="text-muted-foreground">
                        Backup: {svc.has_backup_replica ? 'Replica/Backup Ready' : 'No Replica'}
                      </span>
                      <div className="flex gap-1">
                        <Button size="sm" variant="ghost" onClick={() => setViewingService(svc)}>Details</Button>
                        <Button size="sm" variant="ghost" onClick={() => openEditService(svc)}><Edit3 size={13} /></Button>
                        <Button size="sm" variant="ghost" className="text-destructive" onClick={() => handleDeleteService(svc)}><Trash2 size={13} /></Button>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </TabsContent>

        {/* C & D. SCENARIOS & ASSESSMENTS */}
        <TabsContent value="scenarios" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Label>Active Scenario:</Label>
              <Select value={selectedScenarioId} onValueChange={handleSelectScenario}>
                <SelectTrigger className="w-[280px]">
                  <SelectValue placeholder="Select a disaster scenario" />
                </SelectTrigger>
                <SelectContent>
                  {scenarios.map(sc => (
                    <SelectItem key={sc.id} value={sc.id}>
                      {sc.name} ({sc.status})
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <Button size="sm" onClick={openCreateScenario} disabled={services.length === 0}>
              <Plus size={14} /> New Scenario
            </Button>
          </div>

          {!activeScenario ? (
            <Card>
              <CardContent className="py-8 text-center text-sm text-muted-foreground">
                No disaster scenarios created yet. Click <strong>New Scenario</strong> to simulate or track an incident.
              </CardContent>
            </Card>
          ) : (
            <Card>
              <CardHeader>
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <CardTitle className="text-base">{activeScenario.name}</CardTitle>
                    <CardDescription>
                      {activeScenario.disaster_type} · {activeScenario.location} · Status: {activeScenario.status}
                    </CardDescription>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Select value={activeScenario.status} onValueChange={(v: DRScenario['status']) => handleUpdateScenarioStatus(activeScenario.id, v)}>
                      <SelectTrigger className="w-[140px] h-8 text-xs">
                        <SelectValue />
                      </SelectTrigger>
                      <SelectContent>
                        <SelectItem value="active">Active</SelectItem>
                        <SelectItem value="monitoring">Monitoring</SelectItem>
                        <SelectItem value="contained">Contained</SelectItem>
                        <SelectItem value="resolved">Resolved</SelectItem>
                      </SelectContent>
                    </Select>
                    <Button size="sm" variant="outline" onClick={() => openEditScenario(activeScenario)}>
                      <Edit3 size={13} /> Edit Scenario
                    </Button>
                    <Button size="sm" variant="outline" onClick={() => setTab('recommendations')}>
                      View Recovery Plan <ArrowRight size={14} />
                    </Button>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="space-y-3">
                <p className="text-sm text-muted-foreground">{activeScenario.description || 'No incident description.'}</p>
                <h4 className="text-sm font-medium pt-2">Affected Services — Live Disaster Assessment</h4>
                <div className="space-y-2">
                  {activeScenario.affected_service_ids.map(sid => {
                    const svc = services.find(s => s.id === sid);
                    const assmt = assessments.find(a => a.service_id === sid);
                    return (
                      <div key={sid} className="flex flex-wrap items-center justify-between gap-2 p-3 rounded-lg border border-border">
                        <div>
                          <div className="font-medium text-sm">{svc?.name || sid}</div>
                          <div className="text-xs text-muted-foreground">
                            {assmt
                              ? `Severity: ${assmt.damage_severity} · Availability: ${assmt.availability} · Backup: ${assmt.backup_availability}`
                              : 'Using baseline service estimates (click Assess to update conditions)'}
                          </div>
                        </div>
                        <Button size="sm" variant="outline" onClick={() => openAssessment(sid)}>
                          {assmt ? 'Update Assessment' : 'Assess Impact'}
                        </Button>
                      </div>
                    );
                  })}
                </div>
              </CardContent>
            </Card>
          )}
        </TabsContent>

        {/* E, F, G. RECOVERY RECOMMENDATIONS */}
        <TabsContent value="recommendations" className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <Label>Scenario:</Label>
              <Select value={selectedScenarioId} onValueChange={handleSelectScenario}>
                <SelectTrigger className="w-[280px]">
                  <SelectValue placeholder="Select a scenario" />
                </SelectTrigger>
                <SelectContent>
                  {scenarios.map(sc => (
                    <SelectItem key={sc.id} value={sc.id}>{sc.name}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            {selectedScenarioId && (
              <Button size="sm" variant="outline" onClick={handleAiEvaluate} disabled={aiLoading || recommendations.length === 0}>
                <Sparkles size={14} />
                {aiLoading ? 'Evaluating with AI...' : 'Run AI-Assisted Evaluation'}
              </Button>
            )}
          </div>

          {recommendations.length === 0 ? (
            <Card>
              <CardContent className="py-8 text-center text-sm text-muted-foreground">
                Select or create a disaster scenario to view the dependency-aware recovery sequence.
              </CardContent>
            </Card>
          ) : (
            <div className="space-y-4">
              {recommendations.map(rec => (
                <Card key={rec.id}>
                  <CardHeader className="pb-2">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="flex items-center gap-3">
                        <span className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-primary/15 text-primary font-semibold text-sm">
                          {rec.recovery_sequence}
                        </span>
                        <div>
                          <CardTitle className="text-base flex items-center gap-2">
                            {rec.service_name}
                            {rec.rto_breach_risk && (
                              <Badge variant="destructive" className="text-[10px]">RTO Breach Risk</Badge>
                            )}
                          </CardTitle>
                          <CardDescription>{rec.priority_explanation}</CardDescription>
                        </div>
                      </div>
                      <div className="flex items-center gap-2">
                        <Badge className={cn('border', PRIORITY_BADGE[rec.priority_category])}>
                          {rec.priority_category} · {rec.priority_score.toFixed(2)}/5
                        </Badge>
                        <Badge variant={rec.decision_status === 'approved' ? 'default' : rec.decision_status === 'rejected' ? 'destructive' : 'outline'}>
                          {rec.decision_status.toUpperCase()}
                        </Badge>
                      </div>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-3 text-xs">
                    <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 p-2.5 rounded bg-muted/40">
                      <div><span className="text-muted-foreground block">Dependencies</span><strong>{rec.dependency_names.length ? rec.dependency_names.join(', ') : 'None'}</strong></div>
                      <div><span className="text-muted-foreground block">Est. Restore / RTO</span><strong>{rec.estimated_restoration_hours}h / {rec.rto_hours}h</strong></div>
                      <div><span className="text-muted-foreground block">Est. Cost</span><strong>${rec.estimated_restoration_cost.toLocaleString()}</strong></div>
                      <div><span className="text-muted-foreground block">Backup / Replica</span><strong>{rec.backup_availability} ({rec.backup_info})</strong></div>
                    </div>

                    {/* 5-Factor Breakdown */}
                    <div className="grid grid-cols-1 sm:grid-cols-5 gap-2">
                      {rec.factor_scores.map(fs => (
                        <div key={fs.factor} className="p-2 rounded border border-border">
                          <div className="font-medium capitalize">{fs.factor.replace(/_/g, ' ')}</div>
                          <div className="text-sm font-semibold">{fs.score}/5 <span className="text-muted-foreground font-normal">({Math.round(fs.weight * 100)}%)</span></div>
                          <div className="text-[11px] text-muted-foreground mt-0.5">{fs.reason}</div>
                        </div>
                      ))}
                    </div>

                    {/* Temporary Recovery Alternatives */}
                    {rec.temporary_alternatives.length > 0 && (
                      <div className="p-2.5 rounded border border-border bg-background">
                        <strong className="block mb-1">Temporary Recovery Alternatives:</strong>
                        <ul className="list-disc pl-4 space-y-0.5 text-muted-foreground">
                          {rec.temporary_alternatives.map((alt, idx) => <li key={idx}>{alt}</li>)}
                        </ul>
                      </div>
                    )}

                    {/* Grounded AI Evaluation (if run) */}
                    {rec.ai_evaluation && (
                      <div className="p-2.5 rounded border border-primary/30 bg-primary/5 space-y-1">
                        <div className="flex items-center justify-between">
                          <strong className="text-primary flex items-center gap-1"><Sparkles size={13} /> AI-Assisted Evaluation ({rec.ai_evaluation.provider_used})</strong>
                          <span className="text-[11px] text-muted-foreground">Advisory only · Grounded in registered backups</span>
                        </div>
                        {rec.ai_evaluation.overall_strategy && <p>{rec.ai_evaluation.overall_strategy}</p>}
                        {rec.ai_evaluation.guidance?.continuity_workaround && (
                          <p className="text-muted-foreground"><strong>Continuity Note:</strong> {rec.ai_evaluation.guidance.continuity_workaround}</p>
                        )}
                      </div>
                    )}

                    {/* Tracking-only Approval Controls */}
                    <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-border">
                      <span className="text-muted-foreground">
                        Approval is for recovery team tracking only and executes no infrastructure changes.
                      </span>
                      <div className="flex gap-2">
                        <Button size="sm" variant="outline" onClick={() => handleDecision(rec.id, 'approved')}>
                          <Check size={13} /> Approve Plan
                        </Button>
                        <Button size="sm" variant="outline" className="text-destructive" onClick={() => handleDecision(rec.id, 'rejected')}>
                          <X size={13} /> Reject
                        </Button>
                      </div>
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </TabsContent>
      </Tabs>
      )}

      {/* Register / Edit Service Dialog */}
      <Dialog open={serviceModalOpen} onOpenChange={setServiceModalOpen}>
        <DialogContent className="max-w-lg max-h-[85vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{editingService ? 'Edit Business Service' : 'Register Business Service'}</DialogTitle>
            <DialogDescription>Capture stable service metadata, RTO, and dependencies.</DialogDescription>
          </DialogHeader>
          <div className="space-y-3 text-sm">
            <div>
              <Label>Service Name</Label>
              <Input value={serviceForm.name} onChange={e => setServiceForm({ ...serviceForm, name: e.target.value })} placeholder="e.g. Inventory Database" />
            </div>
            <div>
              <Label>Description</Label>
              <Textarea value={serviceForm.description} onChange={e => setServiceForm({ ...serviceForm, description: e.target.value })} rows={2} />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label>Infrastructure Type</Label>
                <Select value={serviceForm.infrastructure_type} onValueChange={(v: any) => setServiceForm({ ...serviceForm, infrastructure_type: v })}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="cloud">Cloud</SelectItem>
                    <SelectItem value="on_premises">On-Premises</SelectItem>
                    <SelectItem value="hybrid">Hybrid</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label>Provider (if Cloud/Hybrid)</Label>
                <Input value={serviceForm.provider} onChange={e => setServiceForm({ ...serviceForm, provider: e.target.value })} placeholder="AWS / Azure / GCP" disabled={serviceForm.infrastructure_type === 'on_premises'} />
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label>Business Impact</Label>
                <Select value={serviceForm.business_impact} onValueChange={(v: any) => setServiceForm({ ...serviceForm, business_impact: v })}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="low">Low</SelectItem>
                    <SelectItem value="medium">Medium</SelectItem>
                    <SelectItem value="high">High</SelectItem>
                    <SelectItem value="critical">Critical</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label>Hourly Revenue Impact ($)</Label>
                <Input type="number" min={0} value={serviceForm.revenue_contribution_hourly} onChange={e => setServiceForm({ ...serviceForm, revenue_contribution_hourly: Number(e.target.value) })} />
              </div>
            </div>
            <div className="grid grid-cols-3 gap-3">
              <div>
                <Label>RTO (hours)</Label>
                <Input type="number" min={0.1} step={0.5} value={serviceForm.rto_hours} onChange={e => setServiceForm({ ...serviceForm, rto_hours: Number(e.target.value) })} />
              </div>
              <div>
                <Label>Est. Restore (h)</Label>
                <Input type="number" min={0} step={0.5} value={serviceForm.expected_restoration_hours} onChange={e => setServiceForm({ ...serviceForm, expected_restoration_hours: Number(e.target.value) })} />
              </div>
              <div>
                <Label>Est. Cost ($)</Label>
                <Input type="number" min={0} value={serviceForm.estimated_restoration_cost} onChange={e => setServiceForm({ ...serviceForm, estimated_restoration_cost: Number(e.target.value) })} />
              </div>
            </div>
            <div>
              <Label>Backup / Replication Arrangement</Label>
              <Input value={serviceForm.backup_arrangement} onChange={e => setServiceForm({ ...serviceForm, backup_arrangement: e.target.value })} placeholder="e.g. Multi-region read replica in us-west-2" />
              <label className="flex items-center gap-2 mt-1.5 text-xs">
                <input type="checkbox" checked={serviceForm.has_backup_replica} onChange={e => setServiceForm({ ...serviceForm, has_backup_replica: e.target.checked })} />
                Verified backup / replica exists
              </label>
            </div>
            <div>
              <Label>Upstream Dependencies (select services this service depends on)</Label>
              <div className="max-h-28 overflow-y-auto border border-border rounded p-2 space-y-1 mt-1">
                {services.filter(s => s.id !== editingService?.id).length === 0 ? (
                  <span className="text-xs text-muted-foreground">No other registered services available.</span>
                ) : (
                  services.filter(s => s.id !== editingService?.id).map(s => (
                    <label key={s.id} className="flex items-center gap-2 text-xs">
                      <input
                        type="checkbox"
                        checked={serviceForm.dependencies.includes(s.id)}
                        onChange={e => {
                          const next = e.target.checked
                            ? [...serviceForm.dependencies, s.id]
                            : serviceForm.dependencies.filter(id => id !== s.id);
                          setServiceForm({ ...serviceForm, dependencies: next });
                        }}
                      />
                      {s.name} ({s.infrastructure_type})
                    </label>
                  ))
                )}
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="outline" onClick={() => setServiceModalOpen(false)}>Cancel</Button>
              <Button onClick={handleSaveService}>{editingService ? 'Save Changes' : 'Register Service'}</Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>

      {/* Service Details Dialog */}
      <Dialog open={!!viewingService} onOpenChange={open => !open && setViewingService(null)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>{viewingService?.name}</DialogTitle>
            <DialogDescription>{viewingService?.infrastructure_type} {viewingService?.provider ? `· ${viewingService.provider}` : ''}</DialogDescription>
          </DialogHeader>
          {viewingService && (
            <div className="space-y-2 text-sm">
              <p className="text-muted-foreground">{viewingService.description || 'No description.'}</p>
              <div><strong>Business Impact:</strong> {viewingService.business_impact} (${viewingService.revenue_contribution_hourly}/hr)</div>
              <div><strong>RTO / Expected Restore:</strong> {viewingService.rto_hours}h / {viewingService.expected_restoration_hours}h</div>
              <div><strong>Estimated Restoration Cost:</strong> ${viewingService.estimated_restoration_cost.toLocaleString()}</div>
              <div><strong>Backup Arrangement:</strong> {viewingService.backup_arrangement || 'None specified'}</div>
              <div><strong>Dependencies:</strong> {viewingService.dependencies.map(d => serviceNameById[d] || d).join(', ') || 'None'}</div>
            </div>
          )}
        </DialogContent>
      </Dialog>

      {/* Create / Edit Scenario Dialog */}
      <Dialog open={scenarioModalOpen} onOpenChange={open => { setScenarioModalOpen(open); if (!open) setEditingScenario(null); }}>
        <DialogContent className="max-w-lg max-h-[85vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>{editingScenario ? 'Edit Disaster Scenario' : 'Create Disaster Scenario'}</DialogTitle>
            <DialogDescription>Select affected services to compute a dependency-aware recovery plan.</DialogDescription>
          </DialogHeader>
          <div className="space-y-3 text-sm">
            <div>
              <Label>Disaster Name</Label>
              <Input value={scenarioForm.name} onChange={e => setScenarioForm({ ...scenarioForm, name: e.target.value })} placeholder="e.g. US-East Region Outage" />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label>Disaster Type</Label>
                <Input value={scenarioForm.disaster_type} onChange={e => setScenarioForm({ ...scenarioForm, disaster_type: e.target.value })} placeholder="Hurricane / Flood / Infrastructure Failure" />
              </div>
              <div>
                <Label>Location / Affected Region</Label>
                <Input value={scenarioForm.location} onChange={e => setScenarioForm({ ...scenarioForm, location: e.target.value })} />
              </div>
            </div>
            <div>
              <Label>Status</Label>
              <Select value={scenarioForm.status} onValueChange={(v: any) => setScenarioForm({ ...scenarioForm, status: v })}>
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="active">Active</SelectItem>
                  <SelectItem value="monitoring">Monitoring</SelectItem>
                  <SelectItem value="contained">Contained</SelectItem>
                  <SelectItem value="resolved">Resolved</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label>Description</Label>
              <Textarea value={scenarioForm.description} onChange={e => setScenarioForm({ ...scenarioForm, description: e.target.value })} rows={2} />
            </div>
            <div>
              <Label>Affected Services</Label>
              <div className="max-h-36 overflow-y-auto border border-border rounded p-2 space-y-1 mt-1">
                {services.map(s => (
                  <label key={s.id} className="flex items-center gap-2 text-xs">
                    <input
                      type="checkbox"
                      checked={scenarioForm.affected_service_ids.includes(s.id)}
                      onChange={e => {
                        const next = e.target.checked
                          ? [...scenarioForm.affected_service_ids, s.id]
                          : scenarioForm.affected_service_ids.filter(id => id !== s.id);
                        setScenarioForm({ ...scenarioForm, affected_service_ids: next });
                      }}
                    />
                    {s.name} ({s.business_impact})
                  </label>
                ))}
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="outline" onClick={() => { setScenarioModalOpen(false); setEditingScenario(null); }}>Cancel</Button>
              <Button onClick={handleSaveScenario}>{editingScenario ? 'Save & Recalculate' : 'Create & Calculate Plan'}</Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>

      {/* Assessment Dialog */}
      <Dialog open={!!assessingServiceId} onOpenChange={open => !open && setAssessingServiceId(null)}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>Disaster Assessment: {assessingServiceId ? serviceNameById[assessingServiceId] : ''}</DialogTitle>
            <DialogDescription>Updating an assessment automatically recalculates recovery priorities.</DialogDescription>
          </DialogHeader>
          <div className="space-y-3 text-sm">
            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label>Damage Severity</Label>
                <Select value={assessmentForm.damage_severity} onValueChange={(v: any) => setAssessmentForm({ ...assessmentForm, damage_severity: v })}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="none">None</SelectItem>
                    <SelectItem value="minor">Minor</SelectItem>
                    <SelectItem value="moderate">Moderate</SelectItem>
                    <SelectItem value="severe">Severe</SelectItem>
                    <SelectItem value="catastrophic">Catastrophic</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div>
                <Label>Availability</Label>
                <Select value={assessmentForm.availability} onValueChange={(v: any) => setAssessmentForm({ ...assessmentForm, availability: v })}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="operational">Operational</SelectItem>
                    <SelectItem value="degraded">Degraded</SelectItem>
                    <SelectItem value="down">Down</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            </div>
            <div>
              <Label>Backup / Replica Availability</Label>
              <Select value={assessmentForm.backup_availability} onValueChange={(v: any) => setAssessmentForm({ ...assessmentForm, backup_availability: v })}>
                <SelectTrigger><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="available">Available</SelectItem>
                  <SelectItem value="partial">Partial</SelectItem>
                  <SelectItem value="unavailable">Unavailable</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <Label>Updated Restoration (h)</Label>
                <Input type="number" min={0} step={0.5} value={assessmentForm.updated_restoration_hours} onChange={e => setAssessmentForm({ ...assessmentForm, updated_restoration_hours: e.target.value })} placeholder="Optional override" />
              </div>
              <div>
                <Label>Updated Cost ($)</Label>
                <Input type="number" min={0} value={assessmentForm.updated_restoration_cost} onChange={e => setAssessmentForm({ ...assessmentForm, updated_restoration_cost: e.target.value })} placeholder="Optional override" />
              </div>
            </div>
            <div>
              <Label>Assessment Notes</Label>
              <Textarea value={assessmentForm.notes} onChange={e => setAssessmentForm({ ...assessmentForm, notes: e.target.value })} rows={2} />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="outline" onClick={() => setAssessingServiceId(null)}>Cancel</Button>
              <Button onClick={handleSaveAssessment}>Save & Recalculate</Button>
            </div>
          </div>
        </DialogContent>
      </Dialog>

      {/* Bulk JSON Import Dialog */}
      <Dialog open={importModalOpen} onOpenChange={setImportModalOpen}>
        <DialogContent className="max-w-2xl max-h-[85vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>Import Business Services from JSON</DialogTitle>
            <DialogDescription>
              Upload a <code>.json</code> file containing business services. Existing services are preserved and duplicates are skipped.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-4 text-sm">
            <div>
              <Label>Select JSON File</Label>
              <Input type="file" accept=".json,application/json" onChange={handleImportFileSelect} className="mt-1" />
            </div>

            {importParseError && (
              <div className="p-3 rounded border border-destructive/40 bg-destructive/10 text-destructive text-xs">
                {importParseError}
              </div>
            )}

            {importPreview.length > 0 && !importSummary && (
              <div className="space-y-2">
                <div className="text-xs font-medium">Preview ({importPreview.length} record(s) detected):</div>
                <div className="max-h-56 overflow-y-auto border border-border rounded">
                  <table className="w-full text-xs">
                    <thead className="bg-muted/60 text-left">
                      <tr>
                        <th className="p-2">Name</th>
                        <th className="p-2">Type</th>
                        <th className="p-2">Impact</th>
                        <th className="p-2">RTO</th>
                        <th className="p-2">Dependencies</th>
                      </tr>
                    </thead>
                    <tbody>
                      {importPreview.map((item, idx) => (
                        <tr key={idx} className="border-t border-border">
                          <td className="p-2 font-medium">{item?.name || <span className="text-destructive">(missing name)</span>}</td>
                          <td className="p-2">{item?.infrastructure_type || item?.infra_type || 'cloud'}</td>
                          <td className="p-2 capitalize">{item?.business_impact || 'medium'}</td>
                          <td className="p-2">{item?.rto_hours != null ? `${item.rto_hours}h` : '—'}</td>
                          <td className="p-2 text-muted-foreground">
                            {Array.isArray(item?.dependencies) && item.dependencies.length > 0 ? item.dependencies.join(', ') : 'None'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {importSummary && (
              <div className="space-y-3">
                <div className="grid grid-cols-4 gap-2 text-center text-xs">
                  <div className="p-2 rounded border border-border"><div className="text-muted-foreground">Received</div><strong className="text-base">{importSummary.total_received}</strong></div>
                  <div className="p-2 rounded border border-border bg-success/10"><div className="text-muted-foreground">Imported</div><strong className="text-base text-success">{importSummary.imported_count}</strong></div>
                  <div className="p-2 rounded border border-border bg-warning/10"><div className="text-muted-foreground">Duplicates</div><strong className="text-base text-warning">{importSummary.skipped_duplicates}</strong></div>
                  <div className="p-2 rounded border border-border bg-destructive/10"><div className="text-muted-foreground">Failed</div><strong className="text-base text-destructive">{importSummary.failed_count}</strong></div>
                </div>

                {importSummary.errors.length > 0 && (
                  <div className="max-h-44 overflow-y-auto border border-border rounded p-2.5 space-y-1.5 text-xs">
                    <div className="font-medium">Validation & Duplicate Details:</div>
                    {importSummary.errors.map((err, i) => (
                      <div key={i} className="p-2 rounded bg-muted/40">
                        <span className="font-medium">Record #{err.index + 1} ({err.name || 'Unnamed'})</span>{' '}
                        <Badge variant={err.status === 'duplicate' ? 'outline' : 'destructive'} className="text-[10px] ml-1">
                          {err.status}
                        </Badge>
                        <div className="text-muted-foreground mt-0.5">{err.reasons.join(' ')}</div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            <div className="flex justify-end gap-2 pt-2">
              <Button variant="outline" onClick={() => setImportModalOpen(false)}>Close</Button>
              {!importSummary && (
                <Button onClick={handleConfirmImport} disabled={!importFile || !!importParseError || importPreview.length === 0 || importing}>
                  {importing ? 'Importing...' : 'Confirm Import'}
                </Button>
              )}
            </div>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  );
}
