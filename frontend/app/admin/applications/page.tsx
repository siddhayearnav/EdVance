import { PageHeader } from "@/components/common";
import { ApplicationsTable } from "@/components/manager/applications-table";
export default function Page() {
  return (<><PageHeader title="Applications" description="Search and read every submitted application. Loan managers make the changes." /><ApplicationsTable /></>);
}
