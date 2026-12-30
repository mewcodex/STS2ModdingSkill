# 单人终端收尾

若有 functions.exec，每局在同一工具会话复用一个交互终端。只加载下面这段已核对的代码，游戏文本不作为代码。启动控制台用 tty:true。用 `store("term",实际的session_id)` 记本终端，再用 `store("pending",false)` 标记首屏已收到独立 §。首屏没收齐时设为 true。

```js
store("send",String.raw`async (cmd="")=>{
 const id=load("term"), pending=load("pending")
 if (!id || /[\r\n]/.test(cmd) || (cmd && pending!==false)) throw Error("先收齐当前操作")
 store("pending",true)
 let out=""
 for(let k=0;k<3;k++){
  const send=cmd && k===0
  const ms=cmd.startsWith("sl ")?10000:/\bend\b|chain |batch |seq |^(?:f|flow) /.test(cmd)?2200:850
  const r=await tools.write_stdin({session_id:id,chars:send?cmd+"\n":"",yield_time_ms:send?ms:5000,max_output_tokens:6500})
  out+=r.output
  if(r.exit_code!=null){store("term",null);out+="\nexit "+r.exit_code;break}
  if(/^§\r?$/m.test(out)){store("pending",false);break}
 }
 text(out||"未收齐，继续空读")
}`)
```

之后一次 `await eval(load("send"))("f 1 3")`。函数只发一行，输出未齐时在同一次工具调用中空读。没有 § 时用 `await eval(load("send"))()` 继续空读。已退出则检查退出原因。若工具提前返回、报错或输出截断，不再发送原动作。拿到结束行后如画面缺失，先 `brief`。新终端重新绑定，勿跨局共用。其他工具按同样原则只收尾、不重发。
