import { createFileRoute } from '@tanstack/react-router';
import { AppShell } from '@/components/cloud/AppShell';
import { AccountView } from '@/components/cloud/Views';
export const Route = createFileRoute('/account')({ head:()=>({meta:[{title:'Account | Cloud Advisor'},{name:'description',content:'Manage your profile, preferences, and cloud connections.'},{property:'og:title',content:'Account | Cloud Advisor'},{property:'og:description',content:'Manage your profile, preferences, and cloud connections.'},{property:'og:type',content:'website'},{name:'twitter:card',content:'summary_large_image'}]}),component:()=> <AppShell><AccountView/></AppShell> });
