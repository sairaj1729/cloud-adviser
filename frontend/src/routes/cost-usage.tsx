import { createFileRoute } from '@tanstack/react-router';
import { AppShell } from '@/components/cloud/AppShell';
import { CostView } from '@/components/cloud/Views';
export const Route = createFileRoute('/cost-usage')({ head:()=>({meta:[{title:'Cloud costs | Cloud Advisor'},{name:'description',content:'See cloud costs over time and by service.'},{property:'og:title',content:'Cloud costs | Cloud Advisor'},{property:'og:description',content:'See cloud costs over time and by service.'},{property:'og:type',content:'website'},{name:'twitter:card',content:'summary_large_image'}]}),component:()=> <AppShell><CostView/></AppShell> });
