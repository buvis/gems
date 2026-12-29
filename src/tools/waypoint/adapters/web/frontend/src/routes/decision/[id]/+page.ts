import type { PageLoad } from './$types';

// No read here: the address is still the old one, and a login would then return to the wrong page.
export const load: PageLoad = ({ params }) => ({ id: params.id });
