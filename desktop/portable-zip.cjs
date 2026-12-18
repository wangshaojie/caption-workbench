// Use this configuration only for the unpack-and-run Windows ZIP.
const { build } = require('./package.json');
module.exports = {
  ...build,
  win: { ...build.win, target: ['zip'] },
  extraFiles: [{from:'portable.flag',to:'portable.flag'}]
};
