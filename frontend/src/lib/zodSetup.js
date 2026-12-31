import { config } from 'zod';

/*
 * Imported before everything else, because Zod reads this when the first form rule is made. Without it Zod
 * tries to build code while the page runs. Our Content-Security-Policy forbids that, and each try would be
 * reported in the browser's console.
 */
config({ jitless: true });
