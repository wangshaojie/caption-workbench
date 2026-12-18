'use strict';
// Cue ids travel to the Python CLI as repeated "--id" arguments. One selected
// line and a whole batch of lines must reach the command line the same way.
const CUE_ID=/^[A-Za-z0-9_-]{1,80}$/;
function cueId(v) {
  if (typeof v !== 'string' || !CUE_ID.test(v)) throw Error('字幕 ID 不合法');
  return v;
}
function cueIds(input) {
  const ids=[];
  if (input && input.id) ids.push(cueId(input.id));
  if (input && Array.isArray(input.ids)) for (const id of input.ids) ids.push(cueId(id));
  return ids;
}
function appendCueIds(args, input) {
  for (const id of cueIds(input)) args.push('--id=' + id);
  return args;
}
module.exports={cueId, cueIds, appendCueIds};
