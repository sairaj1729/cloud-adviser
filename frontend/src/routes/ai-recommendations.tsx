import { createFileRoute } from '@tanstack/react-router';
import { AppShell } from '@/components/cloud/AppShell';
import { AiRecommendationsView } from '@/components/cloud/Views';

export const Route = createFileRoute('/ai-recommendations')({
  head: () => ({
    meta: [
      { title: 'AI Recommendations | Cloud Advisor' },
      { name: 'description', content: 'AI-powered rightsizing, instance optimization, and ready-to-run CLI commands.' },
      { property: 'og:title', content: 'AI Recommendations | Cloud Advisor' },
      { property: 'og:description', content: 'AI-powered rightsizing, instance optimization, and ready-to-run CLI commands.' },
      { property: 'og:type', content: 'website' },
      { name: 'twitter:card', content: 'summary_large_image' }
    ]
  }),
  component: () => (
    <AppShell>
      <AiRecommendationsView />
    </AppShell>
  )
});
