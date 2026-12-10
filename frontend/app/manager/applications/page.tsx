import { PageHeader } from "@/components/common";
import { ApplicationsTable } from "@/components/manager/applications-table";
export default function Page() {
  return (<><PageHeader title="All applications" description="Search and filter submitted applications." /><ApplicationsTable /></>);
}
