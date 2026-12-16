import { createFileRoute } from '@tanstack/react-router';
import { AppShell } from '@/components/cloud/AppShell';
import { DashboardView } from '@/components/cloud/Views';
export const Route = createFileRoute('/')({ head:()=>({meta:[{title:'Dashboard | Cloud Advisor'},{name:'description',content:'See cloud costs and possible savings across AWS, Azure, and GCP.'},{property:'og:title',content:'Cloud Advisor Dashboard'},{property:'og:description',content:'See cloud costs and possible savings across AWS, Azure, and GCP.'},{property:'og:type',content:'website'},{name:'twitter:card',content:'summary_large_image'}]}),component:()=> <AppShell><DashboardView/></AppShell> });
