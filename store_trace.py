@app.post("/api/store_trace", tags=["Trace"], description="Endpoint used by the coai-eval Framework to store the traces")
async def store_trace(user_id: str, project_id: str, key_hash: str,span: dict, trace:dict = None):
    """
    Store the traces in the tracing database.

    :param user_id: The id of the user to store the traces for.
    :param project_id: The id of the project the traces should be stored in.
    :param span: Then span to store.
    :param trace: The trace to store.
    :return: Confirmation of tracing or errors.
    """
    try:
        user: User = User.objects(user_id=user_id).first()
        if user is None:
            raise HTTPException(status_code=400, detail="User not found.")
        
        project: Project = user.find_project_by_id(project_id)
        
        if project is None:
            raise HTTPException(status_code=400, detail=f"Project {project_id} for user {user_id} not found.")
        
        key: Key = user.find_key_by_hash(key_hash)
        
        
        if key is None:
            raise HTTPException(status_code=400, detail="Key for given user not found.")
       
        if trace:
            trace_object = Trace(**trace)
            trace_object.save()
        ''' 
            Nachträgliche Notiz: tv (=TextValidator) ist das lokal gehostete Modell für die Input/Output Moderation, die entsprechend
            harmful content flaggen soll, kann theoretisch ignoriert werden.
        '''
        if span["attributes"]["output"]:
            span["attributes"]["output_moderation"] = tv.content_moderation(span["attributes"]["output"])
        if span["attributes"]["prompt"]:
            span["attributes"]["prompt_moderation"] = tv.content_moderation(span["attributes"]["prompt"])
        span_object = Span(**span)
        span_object.save()
        return f"Successfully stored trace for project {project_id}."
    except HTTPException as http_exception:
        raise http_exception  # Re-raise the HTTPException to ensure FastAPI handles it
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))