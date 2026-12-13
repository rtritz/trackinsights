/* Hypothetical Result Detail: a mark someone typed in, ranked.
 *
 * Loads the rankings for the mark and fills in the summary; the projections
 * and ranking cards are drawn by result-detail-common.js (shared with the
 * athlete page), loaded first. Values come from data- attributes on
 * #detail-root, not templated into the JavaScript.
 */
document.addEventListener('DOMContentLoaded', async () => {
  const detailRoot = document.getElementById('detail-root');
  const loadingState = document.getElementById('loading-state');
  const errorState = document.getElementById('error-state');
  const errorMessage = document.getElementById('error-message');
  const detailContent = document.getElementById('detail-content');
  const rankingsContainer = document.getElementById('rankings-container');
  const { buildTag } = ResultDetail;

  const data = detailRoot?.dataset || {};
  const eventName = data.eventName || '';
  const timeInput = data.timeInput || '';
  const gender = data.gender || '';
  const year = data.year || '';
  const meetType = data.meetType || 'Sectional';
  const enrollment = data.enrollment || '';
  const gradeLevel = data.gradeLevel || '';

  ResultDetail.wireProjectionsToggle();

  if (!eventName || !timeInput || !gender || !year) {
    loadingState.classList.add('hidden');
    errorMessage.textContent = 'Missing required parameters. Please go back and fill in all fields.';
    errorState.classList.remove('hidden');
    return;
  }

  try {
    const params = new URLSearchParams({ event: eventName, time: timeInput, gender, year, meet_type: meetType });
    if (enrollment) params.set('enrollment', enrollment);
    if (gradeLevel) params.set('grade_level', gradeLevel);
    const result = await TI.fetchJSON(`/api/hypothetical-rank?${params}`);
    if (!result || !result.rankings) throw new Error('Incomplete ranking payload');

    loadingState.classList.add('hidden');
    detailContent.classList.remove('hidden');

    renderSummary(result);
    ResultDetail.renderProjections(result.where_do_i_rank, result.context);
    // Only the comparisons asked for: no grade or enrollment typed in, no card.
    ResultDetail.renderRankings(rankingsContainer, result.rankings, result.context, [
      { key: 'overall', title: 'Overall Rank', description: 'See how this hypothetical performance ranks among all participants for ' },
      { key: 'like_schools', title: 'Similar Enrollment Rank', description: 'See how this performance ranks among participants from schools of similar size for ' },
      { key: 'same_grade', title: 'Grade-Level Rank', description: 'See how this performance ranks among participants in the same grade level for ' },
    ], (key, ranking) => {
      if (key === 'overall') return true;
      if (!ranking) return false;
      if (key === 'same_grade') return Boolean(gradeLevel);
      if (key === 'like_schools') return Boolean(enrollment);
      return true;
    });
  } catch (error) {
    loadingState.classList.add('hidden');
    errorMessage.textContent = error.message || "We couldn't generate rankings for this performance.";
    errorState.classList.remove('hidden');
  }

  function renderSummary(result) {
    const { context, target_result: target } = result;
    document.getElementById('result-title').textContent = `${context.event} • ${context.meet_type}`;
    document.getElementById('result-subtitle').textContent = `${target.result} — Hypothetical Performance`;
    const tags = document.getElementById('result-tags');
    tags.innerHTML = '';
    tags.appendChild(buildTag(`Year: ${context.year}`));
    tags.appendChild(buildTag(`Gender: ${context.gender || 'N/A'}`));
    tags.appendChild(buildTag('Athlete: Hypothetical'));
    if (target.enrollment) tags.appendChild(buildTag(`Enrollment: ${target.enrollment}`));
    if (target.grade) tags.appendChild(buildTag(`Grade: ${target.grade}`));
  }
});
