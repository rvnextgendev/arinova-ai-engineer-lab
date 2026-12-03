import {Component} from '@angular/core';
import {bootstrapApplication} from '@angular/platform-browser';
import {FormsModule} from '@angular/forms';
@Component({selector:'app-root',imports:[FormsModule],template:`
<h1>Employee Leave Management</h1>
<section><h2>Employee</h2><label>Employee token <input type="password" [(ngModel)]="employee"></label>
<label>Days <input type="number" min="1" max="20" [(ngModel)]="days"></label>
<button [disabled]="busy" (click)="request()">Request leave</button></section>
<section><h2>Manager</h2><label>Manager token <input type="password" [(ngModel)]="manager"></label>
<label>Request ID <input [(ngModel)]="id"></label>
<button [disabled]="busy" (click)="decision(true)">Approve</button><button [disabled]="busy" (click)="decision(false)">Reject</button></section>
<pre role="status">{{message}}</pre>`,styles:[`:host{display:block;max-width:760px;margin:40px auto;padding:20px;font:16px system-ui;color:#17304a}section{border:1px solid #ccd5df;border-radius:12px;padding:20px;margin:20px 0}label{display:block;margin:12px 0}input,button{font:inherit;padding:9px;margin:5px}button{background:#174d80;color:white;border:0;border-radius:5px}pre{white-space:pre-wrap}`]})
class App {
 employee='';manager='';days=1;id='';message='';busy=false;
 async send(path:string,token:string,body:object){
 this.busy=true;try{const r=await fetch(path,{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},body:JSON.stringify(body)});const text=await r.text();this.message=r.status+' '+text;if(r.ok&&path==='/leave')this.id=JSON.parse(text).id;}catch(e){this.message=String(e)}finally{this.busy=false}
 }
 request(){return this.send('/leave',this.employee,{days:this.days})}
 decision(approve:boolean){return this.send('/leave/'+encodeURIComponent(this.id)+'/decision',this.manager,{approve})}
}
bootstrapApplication(App);
