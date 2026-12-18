const {createHash}=require('node:crypto');
const {createReadStream}=require('node:fs');
const {writeFile}=require('node:fs/promises');
const {basename}=require('node:path');

module.exports=async ({artifactPaths})=>{
  for(const file of artifactPaths.filter(path=>/\.(zip|exe)$/i.test(path))) {
    const hash=createHash('sha256');
    for await(const bytes of createReadStream(file)) hash.update(bytes);
    await writeFile(file+'.sha256',hash.digest('hex')+'  '+basename(file)+'\n');
  }
  return [];
};
