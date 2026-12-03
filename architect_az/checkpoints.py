import os

def invoke(builder, local_graph, state):
    dsn=os.getenv("STUDIO_DATABASE_URL")
    if not dsn:
        return local_graph.invoke(state)
    from langgraph.checkpoint.postgres import PostgresSaver
    with PostgresSaver.from_conn_string(dsn) as saver:
        saver.setup()
        graph=builder.compile(checkpointer=saver)
        return graph.invoke(state,config={"configurable":{"thread_id":state["id"]}})
