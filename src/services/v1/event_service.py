from src.services.v1 import *

# internal imports
from src.models import Event, EventParticipant
from src.repository.event import (EventRepository,
                                  EventParticipantReadRepository,
                                  EventParticipantWriteRepository)
from src.exception import (
    DatabaseConnectionException, 
    EventNotFoundException,
    EventPhotoNotFoundException,
    UserNotFoundException,
    UserAlreadyExistsException,
    CustomBaseException,
    UnabletoRemovememberException,
    UserUnauthorizedException
)
from src.models import (
    Event, 
    GroupPhoto, 
    EventParticipant, 
)
from src.utils import GenerateEventCode, MIN_CONFIDENCE, MATCH_THRESHOLD, make_thumbnail

from src.services.v1.face_service import crop_face
from src.services.v1.multiple_face_embed_service import dispatch_batch_photo_tasks

logger = logging.getLogger(__name__)

# Uploaded files are saved under server-generated names only. The client's filename is never used
# in a path, which prevents path traversal (e.g. "../../x.jpg") and odd extensions (e.g. ".exe").
ALBUM_DIR = "static/albums"
GROUP_PHOTO_DIR = "group_photo"
_IMAGE_EXTENSIONS = {"image/jpeg": ".jpg", "image/png": ".png"}

def _image_extension(content_type: Optional[str], data: bytes = b"") -> str:
    """Pick the extension from the real image bytes if available, else from the validated content type."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    return _IMAGE_EXTENSIONS.get(content_type, ".jpg")

class EventService:

    def __init__(self, 
                 event_repo : EventRepository,
                 ep_read_repo : EventParticipantReadRepository, 
                 ep_write_repo : EventParticipantWriteRepository):

        self.event_repo = event_repo
        self.ep_read_repo = ep_read_repo
        self.ep_write_repo = ep_write_repo

        
    async def create_event(self, event_create_data, uploaded_group_photo, organizer_id: UUID) -> Event:

        self.upload_dir = GROUP_PHOTO_DIR
        if not os.path.exists(self.upload_dir):
            os.makedirs(self.upload_dir)

        try:

            # Retry loop: event_code is generated randomly, so retry a few times on collision
            for attempt in range(5):
                try:
                    async with self.event_repo.db.begin_nested():
                        event_code = GenerateEventCode.generate_event_code()

                        new_event = await self.event_repo.create_event(
                            create_event_data=event_create_data, 
                            event_code=event_code, 
                            organizer_id=organizer_id
                            )

                    break
                except IntegrityError:
                    # Unique constraint on event_code violated — try a new code
                    continue
            else:
                # Loop exhausted without breaking = all 5 attempts collided
                raise DatabaseConnectionException("Could not generate a unique event code")

            # Save the uploaded group photo to disk, named after the event's unique code
            unique_filename = f"{new_event.code}{_image_extension(uploaded_group_photo.content_type)}"
            file_path = os.path.join(self.upload_dir, unique_filename)

            with open(file_path, "wb") as buffer:
                await asyncio.to_thread(shutil.copyfileobj, uploaded_group_photo.file, buffer)      

            photo_url=f"/{self.upload_dir}/{os.path.basename(file_path)}"

            new_group_photo = await self.event_repo.add_group_photo(photo_url=photo_url, new_event=new_event)
            
            # Organizer is automatically added as the first participant of their own event
            await self.ep_write_repo.add_event_participant(user_id=new_event.organizer_id, event=new_event)
            
            logger.info(f"Group Photo {new_group_photo.group_photo_id} added")
            logger.info(f"Event {new_event.event_id} created with organizer as participant")
            return new_event

        except CustomBaseException:
            # Rollback DB changes and clean up any file already written to disk
            await self.event_repo.db.rollback()
            if 'file_path' in locals() and os.path.exists(file_path):
                os.remove(file_path)
            raise
        except Exception as e:
            # Same cleanup for unexpected errors, wrapped into a consistent exception type
            await self.event_repo.db.rollback()
            if 'file_path' in locals() and os.path.exists(file_path):
                os.remove(file_path)
            logger.error(f"Error in add_event service: {str(e)}", exc_info=True)
            raise DatabaseConnectionException() from e
        
    async def get_all_events(self, skip : int = 0, limit : int = 100 ) -> list["Event"]:
        return await self.event_repo.get_all(skip=skip, limit=limit)

    async def get_event_by_id(self, event_id : UUID) -> "Event":
        event = await self.event_repo.get_event_by_id(event_id)
        return event
    
    async def get_event_by_name(self, event_name : str, user_id : UUID) -> "Event":
        return await self.event_repo.get_event_by_name(event_name, user_id)
    
    async def update_event_details(self, event_id : UUID, event_update) -> "Event":
        event = await self.event_repo.get_event_by_id(event_id)
        await self.event_repo.update_event(
            event=event,
            new_event_name=event_update.new_event_name, 
            new_description=event_update.new_description)
        
    async def delete_event(self, event_id : UUID) -> None:
        event = await self.event_repo.get_event_by_id(event_id=event_id)
        await self.event_repo.delete_event(event=event)

    # Shared authorization check: confirms the user is either the organizer or a co-organizer
    async def check_eligibility(self, event_id: UUID, user_id: UUID):

        event = await self.event_repo.get_event_by_id(event_id=event_id)
        co_org_id = await self.ep_read_repo.get_co_organizer_of_event_by_id(event_id=event_id)

        organizer_id = event.organizer_id
        co_organizer_ids = [ids for ids in co_org_id] if co_org_id else []

        if organizer_id != user_id and user_id not in co_organizer_ids:
                logger.warning(f"User {user_id} is not organizer/co-organizer of event {event_id}, cannot manage members")
                raise UnabletoRemovememberException("Only the event organizer or co-organizers can do this")
        
        return event, co_organizer_ids

    # Membership check: True if the user has joined this event (organizers join automatically on create)
    async def is_event_member(self, event_id: UUID, user_id: UUID) -> bool:
        participant = await self.ep_read_repo.get_event_participant_by_id(participant_id=user_id, event_id=event_id)
        return participant is not None

    # User ids of the event's co-organizers, oldest first; empty when there are none
    async def get_co_organizer_ids(self, event_id: UUID) -> list[UUID]:
        return await self.ep_read_repo.get_co_organizer_of_event_by_id(event_id=event_id) or []

    # Removes a regular participant; organizer/co-organizer initiating this action is validated first
    async def remove_participant_by_organizer_and_co_org(self, user_id : UUID, event_id : UUID, participant_id : UUID):
        
        event, co_organizer_ids = await self.check_eligibility(event_id=event_id, user_id=user_id)

        event_participant = await self.ep_read_repo.get_event_participant_by_id(participant_id=participant_id, event_id=event_id)

        if not event_participant:
            logger.warning(f"Participant {participant_id} not found in event {event_id}")
            raise UserNotFoundException(f"Participant Not Found in Event")
            
        # Organizers/co-organizers can't be removed through this participant-removal path
        if participant_id == event.organizer_id or participant_id in co_organizer_ids:
            logger.warning(f"Participant {participant_id} is an organizer/co-organizer of event {event_id}, cannot be removed this way")
            raise UnabletoRemovememberException("Cannot remove an organizer or co-organizer")

        await self.ep_write_repo.remove_event_participant(event_participant=event_participant)
        await self.event_repo.update_member_count(event_id=event_id, delta=-1)
        logger.info(f"Successfully Removed the Participat")

    # Removes a co-organizer; caller must be the main organizer, or that co-organizer themselves
    async def remove_co_organizer(self, user_id : UUID, event_id : UUID, co_organizer_id : UUID):
        
        event, _ = await self.check_eligibility(event_id=event_id, user_id=user_id)

        # A co-organizer may step down themselves, but only the main organizer can remove other co-organizers
        if user_id != event.organizer_id and user_id != co_organizer_id:
            logger.warning(f"Co-organizer {user_id} tried to remove co-organizer {co_organizer_id} in event {event_id}")
            raise UnabletoRemovememberException("Only the event organizer can remove other co-organizers")

        await self.ep_write_repo.remove_co_organizer(event_id=event_id, user_id=co_organizer_id)
    
    # Lets the main organizer voluntarily step down and leave the event entirely
    async def remove_organizer_by_self(self, user_id : UUID, event_id : UUID):
        
        # 404 if the event does not exist
        await self.event_repo.get_event_by_id(event_id=event_id)

        # 403 if the caller is not the main organizer (member or not)
        event_organizer = await self.ep_read_repo.get_organizer_of_event_by_id(event_id=event_id, user_id=user_id)
        if event_organizer is None:
            logger.warning(f"User {user_id} is not the organizer of event {event_id}, cannot self-remove as organizer")
            raise UserUnauthorizedException("Only the event organizer can step down as organizer")

        event_participant = await self.ep_read_repo.get_event_participant_by_id(participant_id=user_id,
                                                                  event_id=event_id)

        if event_participant is None:
            logger.warning(f"Organizer {user_id} has no participant record in event {event_id}")
            raise UserNotFoundException("Organizer is not a participant of this event")
        
        # The event must always have an owner: hand it to the oldest co-organizer, or refuse
        co_organizer_ids = await self.ep_read_repo.get_co_organizer_of_event_by_id(event_id=event_id)
        if not co_organizer_ids:
            logger.warning(f"Organizer {user_id} tried to step down from event {event_id} with no co-organizer")
            raise HTTPException(status_code=409,
                                detail="Add a co-organizer before stepping down, or delete the event instead")

        # Old organizer leaves the event; the co-organizer becomes the new organizer
        await self.ep_write_repo.remove_event_participant(event_participant=event_participant)
        await self.ep_write_repo.promote_co_organizer(event_id=event_id, user_id=co_organizer_ids[0])
        await self.event_repo.update_member_count(event_id=event_id, delta=-1)

        
    # Promotes an existing participant to co-organizer
    async def add_co_organizer(self, event_id: UUID, user_id: UUID):
        
        existing = await self.ep_read_repo.get_event_co_organizer(event_id=event_id, user_id=user_id)

        if existing:
            logger.warning(f"User {user_id} is already a co-organizer of event {event_id}")
            raise UserAlreadyExistsException("Already a co organizer")
                
        await self.ep_write_repo.add_co_organizer(user_id=user_id, event_id=event_id)

    # Joins an event using its unique event code; fails if user already joined
    async def join_event(self, user_id : UUID, code : str):

        event = await self.event_repo.get_event_by_code(code=code)
        await self.ep_read_repo.check_participant_exist(event_id=event.event_id, user_id=user_id)

        await self.ep_write_repo.add_event_participant(user_id=user_id, event=event)
        await self.event_repo.update_member_count(event_id=event.event_id, delta=1)
        await self._match_earlier_photos(user_id=user_id, event_id=event.event_id)

    # Photos are matched when they are uploaded, so a member who joins later would miss the earlier ones.
    # Their faces are saved: only the comparison runs again here, not the face detection.
    async def _match_earlier_photos(self, user_id: UUID, event_id: UUID) -> None:

        user_embedding = await self.event_repo.get_user_embedding(user_id)
        if user_embedding is None:
            return

        matched = await self.event_repo.match_unmatched_faces(event_id, user_id, user_embedding, MATCH_THRESHOLD)
        logger.info(f"Matched {matched} earlier faces for a new member of event {event_id}")

    async def get_joined_events(self, user_id: UUID, skip: int = 0, limit: int = 100) -> list["EventParticipant"]:
    
        return await self.ep_read_repo.get_joined_events(user_id=user_id, skip=skip, limit=limit)
    
    async def get_all_participants(self, event_id: UUID, skip: int = 0, limit: int = 100):
    
        return await self.ep_read_repo.get_all_participants(event_id=event_id, skip=skip, limit=limit)
        
    # Persists a single uploaded event photo record to the DB
    async def insert_event_photo(self, event_id, user_id, photo_url, photo_type):

        photo_record = await self.event_repo.insert_event_photo(
            event_id=event_id,
            user_id=user_id,
            photo_url=photo_url,
            photo_type=photo_type
        )

        return photo_record
    
    # Persists a face detected+matched in a photo, along with its embedding
    async def insert_detected_face(self, event_photo_id, embedding, matched_user_id):

        await self.event_repo.insert_detected_face(
            event_photo_id=event_photo_id,
            embedding=embedding,
            matched_user_id=matched_user_id
        )

    # Runs RetinaFace detection on an image and filters by confidence threshold
    async def _detect_all_faces(self, img, min_confidence: float = MIN_CONFIDENCE):

        # Offload CPU-bound detection to a threadpool so it doesn't block the event loop
        detections = await run_in_threadpool(RetinaFace.detect_faces, img)
        if not detections:
            return []

        faces = []
        for key, face_data in detections.items():
            if face_data["score"] >= min_confidence:
                faces.append({
                    "facial_area": face_data["facial_area"],  # [x1, y1, x2, y2]
                    "score": face_data["score"],
                })

        return faces
        
    
    async def _upload_single_photo(self, user_id: UUID, file_path: str, event_id: UUID):
        """
        Processes ONE photo: detect faces, generate embeddings, match, save to DB.
        Called once per photo by the Celery task.
        """
        photo_type = file_path.split(".")[-1].lower()

        photo_record = await self.insert_event_photo(
            event_id=event_id,
            user_id=user_id,
            photo_url=file_path,
            photo_type=photo_type
        )

        img = cv2.imread(file_path)

        faces = await self._detect_all_faces(img, MIN_CONFIDENCE)

        # Draw bounding boxes on the image for every detected face (debug/visual aid)
        if isinstance(faces, list):
            for face_data in faces:
                x1, y1, x2, y2 = face_data["facial_area"]
                cv2.rectangle(img, (x1, y1), (x2, y2), (0, 255, 0), 2)

        # For each detected face: crop -> embed -> match against known participants -> save result
        for face in faces:
            cropped = crop_face(img, face["facial_area"])
            embedding = await embedding_service.generate_embedding(cropped)

            if embedding is None:
                # Embedding generation failed for this face — skip it, don't fail the whole photo
                continue

            matched_user_id = await self.event_repo.find_matching_member(event_id, embedding, MATCH_THRESHOLD)

            await self.insert_detected_face(
                event_photo_id=photo_record.event_photo_id,
                embedding=embedding,
                matched_user_id=matched_user_id
            )

        logger.info(f"Photo processed with embedding: {file_path}")
        

    # Returns the file path of one event photo if this user may see it: the organizer and co-organizers
    # see every photo, other members only the photos their own face was matched in
    async def get_photo_file(self, event_id: UUID, event_photo_id: UUID, user_id: UUID, thumbnail: bool = False) -> str:

        event = await self.event_repo.get_event_by_id(event_id)   # 404 if missing
        if not await self.is_event_member(event_id=event_id, user_id=user_id):
            raise UserUnauthorizedException("Only event members can view photos")

        photo = await self.event_repo.get_event_photo(event_id=event_id, event_photo_id=event_photo_id)
        if photo is None:
            raise EventPhotoNotFoundException()

        if user_id != event.organizer_id:
            co_organizers = await self.ep_read_repo.get_co_organizer_of_event_by_id(event_id=event_id) or []
            if user_id not in co_organizers and not await self.event_repo.is_user_in_photo(event_photo_id, user_id):
                raise UserUnauthorizedException("You can only view photos you appear in")

        # Only the file name is taken from the stored path, so the result always stays inside ALBUM_DIR
        file_path = os.path.join(ALBUM_DIR, photo.photo_url.replace("\\", "/").rsplit("/", 1)[-1])
        if not os.path.isfile(file_path):
            logger.error(f"File of event photo {event_photo_id} is missing on disk")
            raise EventPhotoNotFoundException()
        return await self._get_thumbnail_file(file_path) if thumbnail else file_path

    # Returns the file path of the event's group photo; every member may see it
    async def get_group_photo_file(self, event_id: UUID, user_id: UUID, thumbnail: bool = False) -> str:

        event = await self.event_repo.get_event_by_id(event_id)   # 404 if missing
        if not await self.is_event_member(event_id=event_id, user_id=user_id):
            raise UserUnauthorizedException("Only event members can view photos")

        if event.group_photo is None:
            raise EventPhotoNotFoundException()

        # Only the file name is taken from the stored path, so the result always stays inside GROUP_PHOTO_DIR
        file_path = os.path.join(GROUP_PHOTO_DIR, event.group_photo.photo_url.replace("\\", "/").rsplit("/", 1)[-1])
        if not os.path.isfile(file_path):
            logger.error(f"Group photo file of event {event_id} is missing on disk")
            raise EventPhotoNotFoundException()
        return await self._get_thumbnail_file(file_path) if thumbnail else file_path

    # The small copy is made the first time someone asks for it, then reused
    async def _get_thumbnail_file(self, file_path: str) -> str:
        name = os.path.splitext(os.path.basename(file_path))[0] + ".jpg"
        thumbnail_path = os.path.join(ALBUM_DIR, "thumbnails", name)
        if not os.path.isfile(thumbnail_path):
            try:
                await run_in_threadpool(make_thumbnail, file_path, thumbnail_path)
            except (OSError, ValueError, Image.DecompressionBombError) as e:
                logger.warning(f"No thumbnail for {file_path}, sending the original: {e}")
                return file_path
        return thumbnail_path

    # Saves all uploaded photos to disk, then dispatches async processing (face detection/matching) via Celery
    async def upload_multi_event_photos(self, user_id, uploaded_event_photos, event_id):

        _, _ = await self.check_eligibility(event_id=event_id, user_id=user_id)

        saved_paths = []

        for idx, file in enumerate(uploaded_event_photos, 1):
            img_bytes = await file.read()
            unique_filename = f"{uuid6.uuid7()}{_image_extension(file.content_type, img_bytes)}"

            upload_dir = ALBUM_DIR
            if not os.path.exists(upload_dir):
                os.makedirs(upload_dir)

            photo_url = os.path.join(upload_dir, unique_filename)

            with open(photo_url, "wb") as f:
                f.write(img_bytes)

            saved_paths.append(photo_url)

        # Import here to avoid circular import
        # Heavy lifting (detection/embedding/matching) happens asynchronously in Celery workers
        dispatch_batch_photo_tasks(str(user_id), saved_paths, str(event_id))

        return {"message": "Successfully Uploaded the photos"}