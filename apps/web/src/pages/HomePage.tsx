import { WatchlistPanel } from "../components/WatchlistPanel";
import { Page } from "../components/ui";
import { useIsWide } from "../useIsWide";
import TodayPage from "./TodayPage";

/** On a computer the watchlist sits beside every page, so home is today's picks. */
export default function HomePage() {
  const wide = useIsWide();
  if (wide) return <TodayPage />;
  return (
    <Page title="Watchlist">
      <WatchlistPanel />
    </Page>
  );
}
