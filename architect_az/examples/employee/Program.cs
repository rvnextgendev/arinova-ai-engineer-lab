using Npgsql;
using System.Security.Cryptography;
using System.Text;
var builder = WebApplication.CreateBuilder(args);
var app = builder.Build();
var dsn = Environment.GetEnvironmentVariable("LEAVE_DATABASE_URL") ?? throw new InvalidOperationException("Configure LEAVE_DATABASE_URL");
var employeeToken = Environment.GetEnvironmentVariable("LEAVE_EMPLOYEE_TOKEN") ?? throw new InvalidOperationException("Configure employee token");
var managerToken = Environment.GetEnvironmentVariable("LEAVE_MANAGER_TOKEN") ?? throw new InvalidOperationException("Configure manager token");
if (employeeToken == managerToken || employeeToken.Length < 16 || managerToken.Length < 16) throw new InvalidOperationException("Distinct tokens of at least 16 characters required");
await using var db = NpgsqlDataSource.Create(dsn);
await using (var cmd = db.CreateCommand("CREATE TABLE IF NOT EXISTS leave_requests(id uuid PRIMARY KEY, days int NOT NULL CHECK(days BETWEEN 1 AND 20), status text NOT NULL CHECK(status IN ('pending','approved','rejected')))"))
    await cmd.ExecuteNonQueryAsync();
bool Allowed(HttpContext ctx, string token) => CryptographicOperations.FixedTimeEquals(Encoding.UTF8.GetBytes(ctx.Request.Headers.Authorization.ToString()), Encoding.UTF8.GetBytes("Bearer "+token));
app.MapGet("/health", () => Results.Ok(new { status="ok" }));
app.MapPost("/leave", async (HttpContext ctx, LeaveInput input) => {
    if (!Allowed(ctx,employeeToken)) return Results.Unauthorized();
    if (input.Days is < 1 or > 20) return Results.BadRequest();
    var id=Guid.NewGuid();
    await using var conn=await db.OpenConnectionAsync();
    await using var tx=await conn.BeginTransactionAsync(System.Data.IsolationLevel.Serializable);
    await using var balance=new NpgsqlCommand("SELECT COALESCE(SUM(days),0) FROM leave_requests WHERE status IN ('pending','approved')",conn,tx);
    if (Convert.ToInt32(await balance.ExecuteScalarAsync())+input.Days>20) return Results.Conflict();
    await using var cmd=new NpgsqlCommand("INSERT INTO leave_requests VALUES (@id,@days,'pending')",conn,tx);
    cmd.Parameters.AddWithValue("id",id);cmd.Parameters.AddWithValue("days",input.Days);
    await cmd.ExecuteNonQueryAsync();
    await tx.CommitAsync();
    return Results.Ok(new {id,status="pending"});
});
app.MapPost("/leave/{id:guid}/decision", async (HttpContext ctx, Guid id, Decision input) => {
    if (!Allowed(ctx,managerToken)) return Results.Unauthorized();
    await using var cmd=db.CreateCommand("UPDATE leave_requests SET status=@status WHERE id=@id AND status='pending'");
    cmd.Parameters.AddWithValue("id",id);cmd.Parameters.AddWithValue("status",input.Approve?"approved":"rejected");
    return await cmd.ExecuteNonQueryAsync()==1?Results.Ok():Results.Conflict();
});
app.Run();
record LeaveInput(int Days);
record Decision(bool Approve);
