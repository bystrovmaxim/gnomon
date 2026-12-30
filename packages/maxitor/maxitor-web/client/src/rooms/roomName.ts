// src/rooms/roomName.ts
/** A name the server accepts: 1 to 40 characters after trimming (FR-011). */
export function nameIsValid(name: string): boolean {
  const length = [...name.trim()].length;
  return length >= 1 && length <= 40;
}
