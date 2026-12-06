import { AuthPage } from "./features/auth/AuthPage";
import { ImpactPage } from "./features/impact/ImpactPage";
import { NeedsDiscoveryPage } from "./features/needs/NeedsDiscoveryPage";

export function App() {
  const { pathname } = window.location;
  if (pathname.startsWith("/needs")) {
    return <NeedsDiscoveryPage />;
  }
  if (pathname.startsWith("/impact")) {
    return <ImpactPage />;
  }
  return <AuthPage />;
}

export default App;
