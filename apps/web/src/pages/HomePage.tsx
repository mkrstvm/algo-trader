import { WatchlistPanel } from "../components/WatchlistPanel";
import { Page } from "../components/ui";
import { useIsWide } from "../useIsWide";
import PortfolioPage from "./PortfolioPage";

/** On a computer the watchlist sits beside every page, so home is the Portfolio. */
export default function HomePage() {
  const wide = useIsWide();
  if (wide) return <PortfolioPage />;
  return (
    <Page title="Watchlist">
      <WatchlistPanel />
    </Page>
  );
}
