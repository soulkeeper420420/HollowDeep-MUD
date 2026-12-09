import { text } from 'node:stream/consumers';
import { initialWorkflow, transitionWorkflow, workflowView, WorkflowError } from './lib/area-workflow.mjs';

try {
  const {state: saved, actor, request} = JSON.parse(await text(process.stdin));
  const previous = saved ?? initialWorkflow();
  const state = request === null ? previous : transitionWorkflow(previous, request, actor, new Date().toISOString());
  process.stdout.write(JSON.stringify({state: state === previous ? null : state, view: workflowView(state)}));
} catch (error) {
  process.stdout.write(JSON.stringify({
    error: error instanceof SyntaxError ? 'The draft or request is not valid JSON.' : error.message,
    status: error instanceof WorkflowError ? error.status : 422,
  }));
}
