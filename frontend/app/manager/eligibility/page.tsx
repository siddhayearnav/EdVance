import { PageHeader } from "@/components/common";
import { ApplicationsTable } from "@/components/manager/applications-table";
export default function Page() {
  return (
    <>
      <PageHeader title="Eligibility assessments" description="Applications cleared by quality check (PASS or manually resolved) and those already assessed." />
      <ApplicationsTable fixedStatus="QC_CLEARED,ELIGIBILITY_ASSESSED" linkSuffix="?tab=eligibility" emptyText="No applications are ready for eligibility assessment." />
    </>
  );
}
