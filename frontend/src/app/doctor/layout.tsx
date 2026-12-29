import RoleShell from "@/components/RoleShell";
import { DoctorProvider } from "@/components/doctor/DoctorContext";
import DoctorSearch from "@/components/doctor/DoctorSearch";

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <DoctorProvider>
      <RoleShell role="doctor" search={<DoctorSearch />}>
        {children}
      </RoleShell>
    </DoctorProvider>
  );
}
