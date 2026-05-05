"""Barcode manifest and summary workflow helpers."""

from app.models import Photo
from app.models import Session as PhotoSession
from app.schemas import (
    ManifestPhotoResponse,
    SequenceCollisionSummary,
    SequenceGapSummary,
    SessionDeviceSummary,
    SessionManifestResponse,
    SessionSummaryResponse,
)
from app.services.storage_service import StorageService


class ManifestService:
    def __init__(self, storage_service: StorageService) -> None:
        self.storage_service = storage_service

    def sort_photos_by_capture_sequence(self, photos: list[Photo]) -> list[Photo]:
        return sorted(
            photos,
            key=lambda photo: (
                photo.sort_order is None,
                photo.sort_order or 0,
                photo.capture_sequence is None,
                photo.capture_sequence or 0,
                photo.uploaded_at,
            ),
        )

    def get_summary_by_session_key(
        self,
        venue_id: int,
        session_key: str,
        sessions: list[PhotoSession],
    ) -> SessionSummaryResponse:
        photos = [photo for session in sessions for photo in session.photos]
        uploaded_times = [photo.uploaded_at for photo in photos]
        device_ids = {session.device_id for session in sessions}

        device_summaries = []
        for session in sessions:
            session_photos = session.photos
            session_uploads = [photo.uploaded_at for photo in session_photos]
            device_summaries.append(
                SessionDeviceSummary(
                    device_id=session.device_id,
                    venue_id=session.device.venue_id,
                    venue_slug=session.device.venue_slug,
                    device_uuid=session.device.device_uuid,
                    display_name=session.device.display_name,
                    session_id=session.id,
                    session_key_type=session.session_key_type,
                    display_label=session.display_label,
                    photo_count=len(session_photos),
                    first_upload_at=min(session_uploads) if session_uploads else None,
                    last_upload_at=max(session_uploads) if session_uploads else None,
                )
            )

        sequence_groups: dict[int, list[Photo]] = {}
        for photo in photos:
            if photo.capture_sequence is not None:
                sequence_groups.setdefault(photo.capture_sequence, []).append(photo)

        sequence_collisions = [
            SequenceCollisionSummary(
                capture_sequence=sequence,
                photo_count=len(sequence_photos),
                device_ids=sorted({photo.device_id for photo in sequence_photos}),
            )
            for sequence, sequence_photos in sorted(sequence_groups.items())
            if len(sequence_photos) > 1
        ]
        observed_sequences = sorted(sequence_groups)
        sequence_gaps = []
        if observed_sequences:
            start_sequence = observed_sequences[0]
            end_sequence = observed_sequences[-1]
            missing_sequences = [sequence for sequence in range(start_sequence, end_sequence + 1) if sequence not in sequence_groups]
            if missing_sequences:
                sequence_gaps.append(
                    SequenceGapSummary(
                        start_sequence=start_sequence,
                        end_sequence=end_sequence,
                        missing_sequences=missing_sequences,
                    )
                )

        return SessionSummaryResponse(
            venue_id=venue_id,
            session_code=session_key,
            session_key=session_key,
            backend_session_count=len(sessions),
            device_count=len(device_ids),
            photo_count=len(photos),
            first_upload_at=min(uploaded_times) if uploaded_times else None,
            last_upload_at=max(uploaded_times) if uploaded_times else None,
            devices=sorted(device_summaries, key=lambda item: item.device_id),
            sequence_collisions=sequence_collisions,
            sequence_gaps=sequence_gaps,
        )

    def get_manifest_by_session_key(
        self,
        venue_id: int,
        session_key: str,
        sessions: list[PhotoSession],
    ) -> SessionManifestResponse:
        summary = self.get_summary_by_session_key(venue_id, session_key, sessions)
        photos = [photo for session in sessions for photo in session.photos]
        collision_device_ids_by_sequence = {
            collision.capture_sequence: collision.device_ids for collision in summary.sequence_collisions
        }
        manifest_photos = [
            ManifestPhotoResponse(
                photo_id=photo.id,
                photo_uid=photo.photo_uid,
                session_id=photo.session_id,
                session_code=photo.session_code,
                venue_id=photo.venue_id,
                venue_slug=photo.venue_slug,
                device_id=photo.device_id,
                original_filename=photo.original_filename,
                capture_code=photo.capture_code,
                capture_sequence=photo.capture_sequence,
                custom_label=photo.custom_label,
                sort_order=photo.sort_order,
                idempotency_key=photo.idempotency_key,
                local_photo_id=photo.local_photo_id,
                upload_source_path=photo.upload_source_path,
                app_version=photo.app_version,
                device_model=photo.device_model,
                android_version=photo.android_version,
                station_name=photo.station_name,
                content_type=photo.content_type,
                uploaded_at=photo.uploaded_at,
                file_url=self.storage_service.get_file_url(photo.photo_uid),
                has_sequence_collision=(photo.capture_sequence in collision_device_ids_by_sequence if photo.capture_sequence is not None else False),
                sequence_collision_device_ids=collision_device_ids_by_sequence.get(photo.capture_sequence or 0, []),
            )
            for photo in self.sort_photos_by_capture_sequence(photos)
        ]

        return SessionManifestResponse(
            venue_id=summary.venue_id,
            session_code=summary.session_code,
            session_key=summary.session_key,
            backend_session_count=summary.backend_session_count,
            device_count=summary.device_count,
            photo_count=summary.photo_count,
            first_upload_at=summary.first_upload_at,
            last_upload_at=summary.last_upload_at,
            devices=summary.devices,
            sequence_collisions=summary.sequence_collisions,
            sequence_gaps=summary.sequence_gaps,
            photos=manifest_photos,
        )

