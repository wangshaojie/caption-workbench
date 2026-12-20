<script setup lang="ts">
import { computed } from 'vue'
import { RotateCcw } from 'lucide-vue-next'
import { baseStyle, baseTranslationStyle, type BilingualOrder } from './workbench'
import PunctuationToggle from './PunctuationToggle.vue'
const props=defineProps<{styles:{style:typeof baseStyle;translationStyle:typeof baseTranslationStyle;stripPunctuation:boolean;bilingualOrder:BilingualOrder}; disabled:boolean}>()
const track=defineModel<'source'|'target'>('track',{required:true})
type Preset={name:string;font:string;color:string;stroke:string;box:boolean;outline:number}
const presets:Preset[]=[
  {name:'经典白字',font:'Microsoft YaHei',color:'#ffffff',stroke:'#000000',box:false,outline:3},
  {name:'亮黄强调',font:'Microsoft YaHei',color:'#ffdf00',stroke:'#000000',box:false,outline:4},
  {name:'黑底白字',font:'Microsoft YaHei',color:'#ffffff',stroke:'#000000',box:true,outline:6},
  {name:'黑底黄字',font:'Microsoft YaHei',color:'#ffdf00',stroke:'#000000',box:true,outline:3},
  {name:'蓝底白字',font:'Microsoft YaHei',color:'#ffffff',stroke:'#1f4e79',box:true,outline:3},
  {name:'红底白字',font:'Microsoft YaHei',color:'#ffffff',stroke:'#a1302d',box:true,outline:3},
  {name:'宋体白字',font:'SimSun',color:'#fffaf0',stroke:'#000000',box:false,outline:2},
  {name:'楷体黄字',font:'KaiTi',color:'#ffe08a',stroke:'#1a1a1a',box:false,outline:3},
]
const presetKeys=['font','color','stroke','box','outline'] as const
const orders:BilingualOrder[]=['target-top','source-top']
const orderNames:Record<BilingualOrder,string>={'target-top':'译文在上','source-top':'原文在上'}
const positions={top:'顶部',center:'居中',bottom:'底部'}
const colors={color:'文字颜色',stroke:'描边颜色'}
const translated=computed(()=>track.value==='target')
const s=computed(()=>translated.value?props.styles.translationStyle:props.styles.style)
function resetStyle() {Object.assign(s.value,translated.value?baseTranslationStyle:baseStyle)}
function matches(p:Preset) {return presetKeys.every(key=>s.value[key]===p[key])}
function apply({name,...style}:Preset) {Object.assign(s.value,style)}
function sample(p:Preset) {
  return {
    fontFamily:p.font+', sans-serif',
    color:p.color,
    backgroundColor:p.box?p.stroke:'transparent',
    WebkitTextStroke:p.box?'0':Math.max(1,Math.min(3,p.outline*.6))+'px '+p.stroke,
    padding:p.box?'.06em .2em':'0 .15em'
  }
}
</script>
<template>
  <div>
    <div class="between">
      <h2>字幕样式</h2>
      <button type="button" :disabled="disabled" @click="resetStyle"><RotateCcw/>重置{{translated?'译文':'原文'}}样式</button>
    </div>
    <fieldset :disabled="disabled">
      <PunctuationToggle v-model="styles.stripPunctuation"/>
    </fieldset>
    <fieldset :disabled="disabled" class="styles">
      <div class="style-tracks" role="group" aria-label="编辑字幕样式">
        <button type="button" :aria-pressed="!translated" @click="track='source'">
          <span :style="{backgroundColor:props.styles.style.color}"></span>原文样式
        </button>
        <button type="button" :aria-pressed="translated" @click="track='target'">
          <span :style="{backgroundColor:props.styles.translationStyle.color}"></span>译文样式
        </button>
      </div>
      <div class="presets" role="group" aria-label="样式预设">
        <button type="button" v-for="p in presets" :key="p.name" :title="p.name" :aria-label="p.name" :aria-pressed="matches(p)" @click="apply(p)">
          <span :style="sample(p)">字幕</span>
          <small>{{p.name}}</small>
        </button>
      </div>
      <label>字体<select v-model="s.font">
        <option value="Microsoft YaHei">微软雅黑</option><option value="SimHei">黑体</option>
        <option value="SimSun">宋体</option><option value="KaiTi">楷体</option><option>Arial</option><option value="Noto Sans CJK SC">Noto Sans CJK SC</option>
      </select></label>
      <label>字号<input type="range" min="20" max="100" v-model.number="s.size" :style="{'--fill':(s.size-20)*1.25+'%'}"><output>{{s.size}}</output></label>
      <label v-for="(name,key) in colors">{{key==='stroke'&&s.box?'底色':name}}
        <span class="swatch"><input type="color" v-model="s[key]">{{s[key].toUpperCase()}}</span>
      </label>
      <label>{{s.box?'底框间距':'描边'}}<input type="range" min="0" max="10" v-model.number="s.outline" :style="{'--fill':s.outline*10+'%'}"><output>{{s.outline}}</output></label>
      <div class="position">位置<div class="segments">
        <button type="button" v-for="(name,id) in positions" :key="id" :aria-pressed="s.position===id" @click="s.position=id">{{name}}</button>
      </div></div>
      <div class="position">上下顺序<div class="segments" role="group" aria-label="原文和译文的上下顺序">
        <button type="button" v-for="id in orders" :key="id" :aria-pressed="styles.bilingualOrder===id" @click="styles.bilingualOrder=id">{{orderNames[id]}}</button>
      </div></div>
      <label>边距<input type="range" min="0" max="35" :disabled="s.position==='center'" v-model.number="s.margin" :style="{'--fill':s.margin*100/35+'%'}"><output>{{s.margin}}%</output></label>
      <p>样式和上下顺序适用于压制视频及 ASS 字幕；原文与译文位置相同时才区分上下。</p>
    </fieldset>
  </div>
</template>
