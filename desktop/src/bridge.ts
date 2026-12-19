export interface Selection { token:string; name:string; url?:string; audio?:boolean; path?:string }
export interface RecentProject { name:string; title:string; modified:number }
export type Engine = 'faster-whisper'|'whisper.cpp'
export type ModelKind = Engine|'translation'
export type RuntimeGroup='media'|'inference'|'asr'
export type Mirror='auto'|'tsinghua'|'aliyun'|'official'
export type ModelSource='auto'|'modelscope'|'mirror'|'official'
export interface RuntimeInfo {
  groups:Record<RuntimeGroup,{source:'local'|'installed'|'missing';size:number}>
  home:string;warning?:string;python:string;supported:boolean;managed:boolean;cpp:ModelLocations['runtime']
}
export interface AsrModel { size:number; ready:boolean; source:'builtin'|'download'|'cache'|'missing'|'incomplete';entry:string;files:string[];path:string }
export interface ModelLocations {
  directories:Record<ModelKind,string>;runtime:'builtin'|'custom'|'missing'
  mode:'development'|'portable'|'installed'; root:string; defaultRoot:string; custom:boolean; fallback:boolean; warning:string
}
export interface StorageChange {token:string|null;path:string;migrate:boolean}
export interface Service { url:string; model:string; ready:boolean; persistent:boolean; hasKey:boolean }
export interface ServiceDraft { url:string; model:string; key:string; clear:boolean }
export type TranslationTestResult = {original:string;translated:string;elapsedMs:number}|{error:string;elapsedMs?:number}
export interface Result { code:number; data:unknown; error:string }
interface SubtitleText { source:string; translations:Record<string,string> }
export interface ReviewPending { translation:string[]; dubbing:string[] }
export interface Cue extends SubtitleText { id:string; start_ms:number; end_ms:number; plain:SubtitleText; dubbing?:Record<string,string>; locked:boolean; review:string; pending?:ReviewPending }
export interface Pending { line:number; text:string; coverage:number; reason:string }
export interface Project { revision:number; media?:string|null; media_matches?:boolean; audio_track?:number; source_language?:string|null; cues:Cue[]; pending:Pending[] }
export interface Issue { code:string; level:string; detail?:string; time_ms?:number; cue_id?:string; line?:number; reason?:string; text?:string }
export interface Revision { revision:number; reason:string; utc:string }
export interface Job { id:string; status:string; cancel_requested?:boolean; progress?:number | Record<string,unknown>; error?:string; result?:unknown; payload?:Record<string,unknown>; steps?:{name:string;status:string;progress:number;error?:string}[] }
declare global {
  interface Window {
    caption: {
      choose(kind:'modelStorage'|'cacheFolder'):Promise<(Selection & {path:string})|null>;
      choose(kind:string, source?:string):Promise<Selection|null>;
      chooseMany(kind:'media'):Promise<Selection[]>;
      batchOutput(input:{folder:string;stem:string;ext:string;overwrite:boolean;reserved:string[]}):Promise<Selection>;
      recent():Promise<RecentProject[]>;
      drop(file:File):Promise<Selection>;
      audioSignal(token:string|null,track:number):Promise<boolean|null>;
      reveal(token:string):Promise<void>;
      openVideo(token:string):Promise<void>;
      asrModels(engine?:ModelKind):Promise<Record<string,AsrModel>>;
      modelLocations():Promise<ModelLocations>;
      openModelDirectory(engine?:ModelKind):Promise<void>;
      changeModelStorage(token:string|null,migrate:boolean,progress:(received:number,total:number)=>void):Promise<number|null>;
      openModelPage(engine:ModelKind,name:string):Promise<void>;
      downloadModel(name:string,progress:(received:number,total:number)=>void,engine?:ModelKind,source?:ModelSource):Promise<boolean>;
      runtime():Promise<RuntimeInfo>;
      installRuntime(group:RuntimeGroup,mirror:Mirror,manual:boolean,progress:(received:number,total:number)=>void):Promise<RuntimeInfo|null>;
      runtimeLinks(group:RuntimeGroup,mirror:Mirror):Promise<string[]>;
      openRuntimeFolder():Promise<void>;
      cancelDownload():Promise<void>;
      languageModels(input:{url:string;key:string;clear:boolean}):Promise<{models:string[];error?:never}|{error:string;models?:never}>;
      settings(input?:ServiceDraft):Promise<Service>;
      testTranslation(provider:'online'|'offline'|'llm',target:string,draft?:ServiceDraft,email?:string):Promise<TranslationTestResult>;
      cancelLanguage():Promise<void>;
      cancelExport():Promise<void>;
      command(name:string, data:Record<string,unknown>, progress?:
        ((done:number,total:number,batch?:number,workers?:number)=>void) | ((processedMs:number,finishing:boolean)=>void)):Promise<Result>;
    }
  }
}
export const bridge = window.caption;
