import { PageHeader } from "@/components/common";
import { ApplicationsTable } from "@/components/manager/applications-table";
export default function Page() {
  return (
    <>
      <PageHeader title="Decision management" description="Applications awaiting a lending decision and recent decisions. Only authorised officers can record decisions." />
      <ApplicationsTable fixedStatus="ELIGIBILITY_ASSESSED,SANCTIONED,REJECTED" linkSuffix="?tab=decision" emptyText="No applications are awaiting a decision." />
    </>
  );
}
