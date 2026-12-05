import { createRoot } from "react-dom/client";
import { HeroArt, HowItWorks, Trust } from "./Landing";
import { Mark } from "./Mark";
import "./styles.css";

// links to the app from before it moved to /studio/ keep working
if (location.hash.startsWith("#/l/")) location.replace(`/studio/${location.hash}`);

/** The public page: what Video Clipper does, with no library and no data.
 * The app itself is at /studio/, behind the sign-in. */
function Welcome() {
  return (
    <div className="landing">
      <div className="wrap">
        <header className="l-header">
          <a href="/" className="brand"><Mark /> Video Clipper</a>
          <span className="grow" />
          <a href="/studio/" className="btn dark">Open the studio</a>
        </header>

        <section className="hero">
          <div className="hero-copy">
            <span className="eyebrow">Clipping for long talks</span>
            <h1>Long talks in. Shorts people <em>finish</em>, out.</h1>
            <p className="lede">Lectures, podcasts, sermons, interviews. Mark the moments you want: pauses are cut with smooth morphs, the frame holds the main speaker on every camera (or wherever you place it), and captions are timed word by word, right to left for Arabic.</p>
            <p>
              <a href="/studio/" className="btn dark">Open the studio</a>
            </p>
            <p className="hint">Under testing: you'll be asked to sign in. Feedback is welcome at <a href="mailto:hello@furqanlabs.com">hello@furqanlabs.com</a>.</p>
            <Trust where="Online, or on your own computer" />
          </div>
          <HeroArt />
        </section>

        <HowItWorks />
        <footer className="l-footer tc">Video Clipper · part of <a href="https://furqanlabs.com">FurqanLabs</a></footer>
      </div>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(<Welcome />);
