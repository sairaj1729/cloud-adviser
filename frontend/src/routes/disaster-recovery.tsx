import { createFileRoute } from '@tanstack/react-router';
import { AppShell } from '@/components/cloud/AppShell';
import { DisasterRecoveryView } from '@/components/cloud/DisasterRecoveryView';

export const Route = createFileRoute('/disaster-recovery')({
  head: () => ({
    meta: [
      { title: 'Disaster Recovery | Cloud Advisor' },
      { name: 'description', content: 'Business service dependency mapping, disaster impact assessment, and prioritized recovery planning.' },
    ],
  }),
  component: () => (
    <AppShell>
      <DisasterRecoveryView />
    </AppShell>
  ),
});
