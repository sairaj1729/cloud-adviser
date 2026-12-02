import { createFileRoute } from '@tanstack/react-router';
import { AppShell } from '@/components/cloud/AppShell';
import { UtilizationView } from '@/components/cloud/Views';
export const Route = createFileRoute('/low-utilization')({ head:()=>({meta:[{title:'Utilization | Cloud Advisor'},{name:'description',content:'Monitor multi-cloud CPU and memory utilization across idle, optimal, and high-load bands.'},{property:'og:title',content:'Utilization | Cloud Advisor'},{property:'og:description',content:'Analyze cloud resource utilization across all thresholds and identify optimization or scaling needs.'},{property:'og:type',content:'website'},{name:'twitter:card',content:'summary_large_image'}]}),component:()=> <AppShell><UtilizationView/></AppShell> });
