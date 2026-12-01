using Microsoft.Data.Sqlite;
var app = WebApplication.CreateBuilder(args).Build();
SqliteConnection Open(){var c=new SqliteConnection("Data Source=employees.db");c.Open();return c;}
using(var c=Open()){using var cmd=c.CreateCommand();cmd.CommandText="CREATE TABLE IF NOT EXISTS employees(id INTEGER PRIMARY KEY, name TEXT NOT NULL)";cmd.ExecuteNonQuery();}
app.MapGet("/api/employees",()=>{using var c=Open();using var cmd=c.CreateCommand();cmd.CommandText="SELECT id,name FROM employees";using var r=cmd.ExecuteReader();var list=new List<object>();while(r.Read())list.Add(new{id=r.GetInt64(0),name=r.GetString(1)});return list;});
app.MapPost("/api/employees",(Employee e)=>{if(string.IsNullOrWhiteSpace(e.Name))return Results.BadRequest();using var c=Open();using var cmd=c.CreateCommand();cmd.CommandText="INSERT INTO employees(name) VALUES ($name)";cmd.Parameters.AddWithValue("$name",e.Name);cmd.ExecuteNonQuery();return Results.Ok();});
app.MapGet("/",()=>Results.Content("""
<html><body style="font:18px system-ui;max-width:700px;margin:50px auto"><h1>Employee Management</h1><input id="n" placeholder="Employee name"><button onclick="add()">Add employee</button><pre id="list"></pre><script>async function load(){document.getElementById('list').textContent=JSON.stringify(await (await fetch('/api/employees')).json(),null,2)}async function add(){await fetch('/api/employees',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:document.getElementById('n').value})});load()}load()</script></body></html>
""","text/html"));
app.Run("http://localhost:5080");
record Employee(string Name);
