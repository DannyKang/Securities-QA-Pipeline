/**
 * msw server setup for integration tests.
 */
import { setupServer } from 'msw/node';
import { chatHandlers } from './handlers';

export const server = setupServer(...chatHandlers);
