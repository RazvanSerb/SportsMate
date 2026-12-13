import { Link } from 'react-router-dom';
import Footer from '../../components/Footer/Footer';
import styles from './Home.module.css';

export function HomePage() {
  return (
    <div className={styles.page}>
      <section className={styles.hero}>
        <div className={styles.heroLeft}>
          <h1 className={styles.heroHeading}>
            <span className={styles.mottoLine}>Organise<span className={styles.accentDot}>.</span></span>
            <span className={styles.mottoLine}>Play<span className={styles.accentDot}>.</span></span>
            <span className={styles.mottoLine}>Connect<span className={styles.accentDot}>.</span></span>
          </h1>

          <p className={styles.subheading}>
            Where every game starts with the right team.
          </p>

          <div className={styles.heroBtns}>
            <Link to="/register" className={`${styles.heroBtn} ${styles.heroBtnAccent} ${styles.heroBtnWide}`}>
              <span className={styles.heroBtnInner}>Join Our Community →</span>
            </Link>
          </div>
        </div>

        <div className={styles.heroRight}>
          <div className={styles.matesText} aria-hidden="true">
          <div className={styles.matesImageBg}>
            <div className={styles.matesTextOverlay}>
              <span className={`${styles.matesLetter} ${styles.matesRow1}`}>FIND</span>
              <span className={`${styles.matesLetter} ${styles.matesRow2}`}>YOUR</span>
              <span className={`${styles.matesLetter} ${styles.matesRow3}`}>MATES</span>
            </div>
          </div>
        </div>
        </div>
      </section>
      <Footer />
    </div>
  );
}
